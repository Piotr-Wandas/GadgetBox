"""Odczyt i preflight manifestu dostawy GB-10/11/12. Bez zapisu do źródła."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from etl.config.contracts import GENERATORS, SOURCES, Contract, resolve
from etl.extract.formats import FormatError, reader_for


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


class DeliveryError(Exception):
    """Kontrolowany błąd bez wartości danych osobowych."""

    def __init__(self, code, message, source="manifest", table="delivery", key="manifest.json"):
        super().__init__(message)
        self.code, self.source, self.table, self.key = code, source, table, key


@dataclass(frozen=True)
class InputFile:
    relative: str
    path: Path
    digest: str
    count: int
    spec: Contract
    scope: str = ""


@dataclass(frozen=True)
class Delivery:
    directory: Path
    digest: str
    day: date
    generator: str
    version: str
    seed: int
    files: tuple[InputFile, ...]

    @property
    def sources(self):
        return sorted({f.spec.source for f in self.files})


def source_hints(directory):
    sources = [s for s in SOURCES if (Path(directory) / s).is_dir()]
    return sources or ["manifest"]


def _file_error(code, item, message):
    return DeliveryError(code, message, item.spec.source, item.spec.table, item.relative)


def load_bytes(item):
    """Bajty pliku zgodne z hashem manifestu; ponowna kontrola także w transakcji."""
    try:
        if item.path.is_symlink() or item.path.parent.is_symlink():
            raise _file_error("T-06", item, "Dowiązanie w ścieżce pliku.")
        raw = item.path.read_bytes()
    except OSError as exc:
        raise _file_error("T-06", item, "Nie można odczytać deklarowanego pliku.") from exc
    if sha256(raw) != item.digest:
        raise _file_error("T-06", item, "Niezgodny SHA-256.")
    return raw


def check_file(item):
    """Hash, liczność i nagłówek (T-01/T-06). Zwraca zweryfikowane bajty."""
    raw = load_bytes(item)
    try:
        count, header_error = reader_for(item.spec).inspect(item.spec, raw)
    except FormatError as exc:
        raise _file_error(exc.code, item, str(exc)) from exc
    if count != item.count:
        raise _file_error("T-06", item, "Liczba rekordów różna od manifestu.")
    if header_error is not None:
        raise _file_error(header_error.code, item, str(header_error))
    return raw


def records(item, raw):
    """Rekordy pliku z bajtów zwróconych przez check_file()."""
    return reader_for(item.spec).records(item.spec, raw)


def read_csv(item):
    """Zgodność z API GB-14: nagłówek i rekordy CSV po pełnej kontroli pliku."""
    raw = check_file(item)
    return reader_for(item.spec).header_rows(item.spec, raw)


def _manifest(directory, mp):
    try:
        if directory.is_symlink() or mp.is_symlink():
            raise DeliveryError("T-06", "Dowiązanie w ścieżce dostawy.")
        raw = mp.read_bytes()
        manifest = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DeliveryError("T-07", "Brak czytelnej deklaracji danych syntetycznych.") from exc
    if not isinstance(manifest, dict) or manifest.get("synthetic") is not True:
        raise DeliveryError("T-07", "Brak synthetic=true.")
    return raw, manifest


def inspect_delivery(directory):
    """Pełny preflight: manifest, ścieżki, właściciel pliku, hash, liczność, nagłówki."""
    directory = Path(directory)
    mp = directory / "manifest.json"
    raw, manifest = _manifest(directory, mp)
    try:
        day = date.fromisoformat(manifest["data_day"])
        if day.isoformat() != directory.name or day.isoformat() != manifest["data_day"]:
            raise ValueError
        version, seed = manifest["generator_version"], manifest["seed"]
        if (not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", version)
                or type(seed) is not int or not -(2**63) <= seed < 2**63):
            raise ValueError
        if not isinstance(manifest["files"], list) or not manifest["files"]:
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise DeliveryError("T-06", "Niezgodne metadane manifestu lub dzień danych.") from exc
    generator = manifest.get("generator")
    if generator not in GENERATORS:
        # Kod generatora nie należy do T-06/T-07; dostawa nie jest importowana.
        raise DeliveryError(None, "Nieznany generator manifestu (GB-09: GB-10, GB-11, GB-12).")
    files = []
    seen = set()
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise DeliveryError("T-06", "Nieprawidłowy wpis pliku w manifeście.")
        relative = entry.get("path")
        # Ścisła allowlista jednocześnie chroni przed ../ i ścieżkami bezwzględnymi.
        resolved = resolve(relative)
        if resolved is None:
            raise DeliveryError(None, "Nieobsługiwany plik manifestu; nie pomijamy dostawy częściowo.")
        spec, scope = resolved
        if generator not in spec.generators:
            raise DeliveryError(None, "Plik nie należy do generatora manifestu według GB-09.",
                                spec.source, spec.table, relative)
        if relative in seen:
            raise DeliveryError("T-06", "Powtórzona ścieżka w manifeście.")
        seen.add(relative)
        digest, count = entry.get("sha256"), entry.get("rows")
        if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or type(count) is not int or not 0 <= count < 2**31):
            raise DeliveryError("T-06", "Niepoprawny hash lub liczność manifestu.")
        path = directory / relative
        if not path.resolve().is_relative_to(directory.resolve()):
            raise DeliveryError("T-06", "Ścieżka poza katalogiem dostawy.")
        files.append(InputFile(relative, path, digest, count, spec, scope))
    actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*")
              if p.is_file() and p != mp}
    if actual != seen:
        missing = sorted(seen - actual)
        if missing:
            item = next(f for f in files if f.relative == missing[0])
            raise _file_error("T-06", item, "Brak deklarowanego pliku.")
        raise DeliveryError("T-06", "Dostawa ma pliki nieujęte w manifeście.")
    delivery = Delivery(directory, sha256(raw), day, generator, version, seed,
                        tuple(sorted(files, key=lambda x: x.relative)))
    # Walidacja krytyczna wszystkich plików przed zapisem danych.
    for item in delivery.files:
        check_file(item)
    return delivery


def recheck_manifest(delivery):
    try:
        raw = (delivery.directory / "manifest.json").read_bytes()
    except OSError as exc:
        raise DeliveryError("T-06", "Manifest zniknął podczas importu.") from exc
    if sha256(raw) != delivery.digest:
        raise DeliveryError("T-06", "Manifest zmieniono podczas importu.")
