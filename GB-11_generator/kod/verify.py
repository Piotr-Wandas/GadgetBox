"""Ponowny odczyt plików zapisanych na dysku, uzgodnienie z GB-10."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from audit import CODES as CONTROL_CODES
from audit import Balance, Cases, Logistics, cents
from common import (
    CAMPS,
    CODES,
    SCHEMA,
    VERSION,
    WH,
    Input,
    dates,
    read,
    require,
    save,
    sha,
)


def read_day(folder, totals, seed):
    m = json.loads((folder / "manifest.json").read_bytes())
    require(m.get("synthetic") is True, "T-07")
    require(
        m["data_day"] == folder.name
        and m["generator"] == "GB-11"
        and m["seed"] == seed
        and m["generator_version"] == VERSION,
        str(folder),
    )
    files = {f.relative_to(folder).as_posix() for f in folder.glob("*/*") if f.is_file()}
    require(len(m["files"]) == len(files) and files == {f["path"] for f in m["files"]}, "Pliki manifestu")
    data = {}
    for f in m["files"]:
        path = folder / f["path"]
        require(sha(path) == f["sha256"], "T-06 SHA-256 " + str(path))
        fields = SCHEMA["stock" if path.stem.startswith("stock_") else path.stem].split(",")
        with path.open(encoding="utf-8", newline="") as stream:
            if path.suffix == ".csv":
                reader = csv.reader(stream)
                require(next(reader) == fields, "T-01 Nagłówek " + str(path))
                rows = list(reader)
                require(all(len(r) == len(fields) for r in rows), str(path))
            else:
                rows = [json.loads(line) for line in stream]
                require(all(set(r) == set(fields) for r in rows), str(path))
        require(len(rows) == f["rows"], "T-06 Liczność " + str(path))
        data[f["path"]] = rows
        totals[f["path"]] += len(rows)
    return data


def check_web(d, day, src, cases, example):
    stats = cases.stats
    sessions = {s["session_id"]: s for s in d["web/sessions.jsonl"]}
    carts = {c["cart_id"]: c for c in d["web/carts.jsonl"]}
    require(
        len(sessions) == len(d["web/sessions.jsonl"]) and len(carts) == len(d["web/carts.jsonl"]), "Duplikat"
    )
    expected = {o["order_number"]: (o, items) for o, items in src.purchases[day]}
    grouped = defaultdict(list)
    ids = set()
    for e in d["web/events.jsonl"]:
        if e["event_id"] == "ERR-E-STATUS":
            require(day == src.start and e["event_type"] == "invalid_status", "T-05")
            cases.hit("T-05", "web/events.jsonl", e["event_id"])
            continue
        if e["event_id"] == "ERR-E-SESSION":
            require(
                day == src.start and e["session_id"] not in sessions and e["event_type"] == "session_start",
                "B-13",
            )
            cases.hit("B-13", "web/events.jsonl", e["event_id"])
            continue
        sid = e["session_id"]
        require(sid in sessions and e["event_id"].startswith(f"E-{sid}-") and e["event_id"] not in ids, sid)
        ids.add(e["event_id"])
        grouped[sid].append(e)
    require(grouped.keys() == sessions.keys(), day)
    campaigns = {c[0]: c[3:] for c in CAMPS}
    for sid, events in grouped.items():
        s = sessions[sid]
        require(
            sid.startswith("S-" + day + "-") and s["device"] in ("desktop", "mobile", "tablet", "unknown"),
            sid,
        )
        times = [datetime.fromisoformat(e["event_at"]) for e in events]
        require(
            events[0]["event_at"] == s["started_at"]
            and times == sorted(times)
            and all(t.tzinfo and t.date().isoformat() == day for t in times),
            sid,
        )
        kinds = [e["event_type"] for e in events]
        require(
            kinds[0] == "session_start" and all(e["has_consent"] is s["has_consent"] for e in events), sid
        )
        if s["has_consent"] is False:
            require(
                len(events) == 1 and all(s[k] is None for k in ("utm_source", "utm_medium", "utm_campaign")),
                sid,
            )
            stats["no_consent"] += 1
            continue
        require(s["has_consent"] is True, sid)
        if s["utm_campaign"] == "ERR-WEB":
            require(day == src.start and s["utm_campaign"] not in campaigns, "RZ-03")
            cases.hit("RZ-03", "web/sessions.jsonl", sid)
        elif s["utm_campaign"]:
            require(campaigns[s["utm_campaign"]] == [s["utm_source"], s["utm_medium"]], sid)
        seen = [e["offer_code"] for e in events if e["event_type"] == "product_view"]
        added = [e["offer_code"] for e in events if e["event_type"] == "add_to_cart"]
        require(seen and set(added) <= set(seen), sid)
        for event in events:
            if event["event_type"] == "product_view" and event["offer_code"] not in src.web_codes:
                require(day == src.start and event["offer_code"] == "ERR-OFFER", sid)
                cases.hit("RZ-01", "web/events.jsonl", event["event_id"])
        shape = ["session_start"] + ["product_view"] * len(seen) + ["add_to_cart"] * len(added)
        if "checkout" in kinds:
            require(added, sid)
            shape.append("checkout")
        num = events[-1]["order_number"]
        if num:
            require("checkout" in kinds and num in expected, sid)
            shape.append("purchase")
            order, items = expected.pop(num)
            require(
                seen == added == [it[2] for it in items] and events[-1]["event_at"] == order["ordered_at"],
                num,
            )
            stats["purchase"] += 1
            if not example or num == "SKL-000123":
                example.update(
                    day=day, session_id=sid, order_number=num, offer_code=seen, sku=[it[1] for it in items]
                )
        require(shape == kinds and all(e["order_number"] is None for e in events[:-1]), sid)
        if added:
            cart = carts.pop("C-" + sid)
            require(
                cart["session_id"] == sid
                and cart["order_number"] == num
                and cart["created_at"] == events[kinds.index("add_to_cart")]["event_at"]
                and cart["item_count"] == (sum(i[3] for i in items) if num else 1)
                and all(
                    e["cart_id"] == cart["cart_id"]
                    for e in events
                    if e["event_type"] in ("add_to_cart", "checkout")
                ),
                sid,
            )
        stats[kinds[-1] + "_end"] += 1
    require(not expected and not carts, "Niezgodne zakupy lub koszyki")


def verify(src, out, full):
    params = json.loads((out / "parametry.json").read_bytes())
    require(params["input_hashes"] == src.fingerprints, "Zmienione wejście GB-10")
    src.web_codes = set(src.offers.values())
    totals, stats, example = Counter(), Counter(), {}
    require(
        params["version"] == VERSION and params["start"] == src.start and params["end"] == src.end,
        "Niezgodne parametry",
    )
    cases = Cases(stats)
    logistics = Logistics(src, params["seed"])
    balance = Balance(src, logistics.schedule)
    require(
        params["absent"] == [src.start, WH[0], balance.absent]
        and params["zero"] == [src.start, WH[0], balance.zero],
        "Klucze migawek",
    )
    for code in ("T-01", "T-06", "T-07"):
        try:
            read_day(out / "testy_negatywne" / code / src.start, Counter(), params["seed"])
        except ValueError as exc:
            require(str(exc).startswith(code), f"{code} zamiast {exc}")
        else:
            raise ValueError("Brak błędu " + code)
    root = out / "dostawy"
    folders = sorted(p for p in root.iterdir() if p.is_dir())
    require([p.name for p in folders] == list(dates(src.start, src.tail)), "Historia")
    for folder in folders:
        day = folder.name
        require(day <= src.tail, "Poza horyzontem")
        d = read_day(folder, totals, params["seed"])
        if day == src.start:
            for name in ("warehouses", "campaigns", "carriers"):
                require(next(v for k, v in d.items() if k.endswith("/" + name + ".csv")) == CODES[name], name)
        before = set(cases.found)
        used = logistics.day(day, d, cases)
        balance.day(day, d, used, cases)
        if day <= src.end:
            check_web(d, day, src, cases, example)
            campaigns = defaultdict(list)
            for date_, code, amount in d["ads/campaign_costs.csv"]:
                require(date_ == day, "Data kampanii")
                cents(amount)
                if code == "ERR-CAMP":
                    require(day == src.start and code not in {c[0] for c in CAMPS}, "B-14")
                    cases.hit("B-14", "ads/campaign_costs.csv", day + "|" + code)
                else:
                    campaigns[code].append(amount)
            require(set(campaigns) == {c[0] for c in CAMPS}, day)
            for code, values in campaigns.items():
                if day == src.start and code in (CAMPS[1][0], CAMPS[2][0]):
                    conflict = code == CAMPS[1][0]
                    require(len(values) == 2 and len(set(values)) == (2 if conflict else 1), code)
                    cases.hit("T-04" if conflict else "RZ-08", "ads/campaign_costs.csv", day + "|" + code)
                else:
                    require(len(values) == 1, code)
        cases.close_day(d, before)
    parcels = logistics.finish()
    require(set(cases.found) == CONTROL_CODES and stats["zero_example"] == 1, "Niepełne pokrycie GB-09")
    listed = list(read(out / "control_cases.csv"))
    require(sorted(cases.listed) == sorted(list(r.values()) for r in listed), "Listy kontroli")
    n = totals["web/events.jsonl"] - stats["T-05"] - stats["B-13"]
    stocks = sum(totals[f"erp/stock_{w}.csv"] for w in WH)
    require(n >= params["minimum"] and stats["purchase"] and stats["no_consent"], "Wolumen WWW")
    opening = sum(balance.opening.values()) + 5 * len(WH) * len(balance.initialized)
    closing = sum(balance.qty.values())
    require(
        balance.checked == stocks and opening + balance.received - balance.issued == closing,
        "Bilans zamknięcia magazynów",
    )
    if full:
        require(
            src.preset == "full" and len(src.days) >= 730 and n >= 1_000_000 and stocks >= 4_380_000,
            "Nie osiągnięto pełnej skali",
        )
    result = dict(
        result="PASS",
        full_check=full,
        gb10=src.version,
        gb11=VERSION,
        seed=params["seed"],
        first=src.start,
        last=src.end,
        last_logistics=src.tail,
        stock_days=len(src.days),
        stock_files=len(src.days) * len(WH),
        stock_rows=stocks,
        valid_events=n,
        gb10_check=src.preflight,
        multi=parcels,
        rz02_gb10=src.rz02,
        balance=dict(
            checked=balance.checked,
            issued=balance.issued,
            received=balance.received,
            transferred=balance.moved,
            opening=opening,
            closing=closing,
        ),
        negative_deliveries=["T-01", "T-06", "T-07"],
        raw_rows=dict(sorted(totals.items())),
        checks=dict(stats),
        example=example,
        zero=params["zero"],
        absent=params["absent"],
        controls=listed,
        excluded_from_receipts=sorted(src.missing),
        manifests=len(folders),
        manifest_list_sha256=manifest_digest(folders),
        input_hashes=src.fingerprints,
    )
    save(out / "raport.json", result)
    print(
        "PASS", src.start, src.end, "zdarzenia poprawne:", n, "migawki:", stocks, "zakupy:", stats["purchase"]
    )


def manifest_digest(folders):
    import hashlib

    return hashlib.sha256("".join(sha(f / "manifest.json") for f in folders).encode()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gb10", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    verify(Input(args.gb10), args.out, args.full)
