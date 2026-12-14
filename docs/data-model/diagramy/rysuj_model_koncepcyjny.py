"""Rysuje diagramy modelu koncepcyjnego GadgetBox (etap 2, GB-09).

Źródłem prawdy są struktury ENCJE i DIAGRAMY poniżej; pliki PNG są z nich generowane.
Uruchomienie (wymaga Pillow: pip install pillow):

    python docs/data-model/diagramy/rysuj_model_koncepcyjny.py

Notacja: kurza łapka (crow's foot). Ramka przerywana = encja z innego obszaru.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
S = 2  # skala rysunku (ostrość)

BOX_W, BOX_H = 270, 80
COL, ROW = 450, 200
MARGIN_X, TOP, BOTTOM_PAD = 170, 120, 40
LEGEND_H = 120

FONTS = Path("C:/Windows/Fonts")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (name, "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(str(FONTS / candidate), size * S)
        except OSError:
            try:
                return ImageFont.truetype(candidate, size * S)
            except OSError:
                continue
    raise SystemExit("Brak czcionki TrueType")


F_TITLE = font("segoeuib.ttf", 24)
F_SUB = font("segoeui.ttf", 14)
F_BOX = font("segoeuib.ttf", 16)
F_NOTE = font("segoeui.ttf", 13)
F_EDGE = font("segoeuii.ttf", 13)
F_LEG = font("segoeui.ttf", 13)

TEXT = (23, 43, 77)
MUTED = (80, 95, 121)
LINE = (66, 82, 110)

AREAS = {
    "A": ("Produkt i asortyment", (222, 235, 255), (7, 71, 166)),
    "B": ("Sprzedaż", (227, 252, 239), (0, 102, 68)),
    "C": ("Klienci, ruch na stronie i marketing", (234, 230, 255), (64, 50, 148)),
    "D": ("Magazyn i logistyka", (255, 250, 230), (172, 107, 8)),
    "E": ("Zwroty i reklamacje", (255, 235, 230), (191, 38, 0)),
    "F": ("Ładowanie danych i dane wspólne", (244, 245, 247), (66, 82, 110)),
}

# id: (nazwa, krótki opis, obszar)
ENCJE = {
    "KATEGORIA": ("Kategoria", "z podkategoriami; próg zalegania", "A"),
    "UPRAWNIENIE": ("Uprawnienie do kategorii", "użytkownik raportu (RLS)", "A"),
    "MARKA": ("Marka", "", "A"),
    "PRODUKT": ("Produkt", "model, np. słuchawki X", "A"),
    "SKU": ("Wariant (SKU)", "kolor lub wersja; zestaw też jest SKU", "A"),
    "ALIAS_SKU": ("Alias SKU", "EAN, kod oferty w kanale", "A"),
    "SKLADNIK": ("Składnik zestawu", "SKU w zestawie × ilość", "A"),
    "KOSZT_SKU": ("Wersja kosztu SKU", "SCD2: pełny koszt od–do", "A"),
    "CENA_SKU": ("Wersja ceny SKU", "SCD2: cena w kanale od–do", "A"),
    "KANAL": ("Kanał sprzedaży", "sklep, marketplace", "B"),
    "PLAN": ("Plan sprzedaży", "miesiąc × kanał × wersja", "B"),
    "ZAMOWIENIE": ("Zamówienie", "typ: sprzedaż albo wymiana", "B"),
    "PLATNOSC": ("Płatność", "pierwsza wyznacza dzień sprzedaży", "B"),
    "STATUS_ZAM": ("Zmiana statusu zamówienia", "historia statusów", "B"),
    "POZYCJA": ("Pozycja zamówienia", "SKU × ilość, rabaty, prowizja", "B"),
    "PROMOCJA": ("Promocja", "akcja lub kod rabatowy", "B"),
    "KOREKTA": ("Korekta sprzedaży", "w okresie zatwierdzenia", "B"),
    "KLIENT": ("Klient", "SCD2: segment B2C / B2B", "C"),
    "ALIAS_KLIENTA": ("Identyfikator klienta w kanale", "konto sklepu, login marketplace", "C"),
    "SESJA": ("Sesja", "urządzenie, źródło, zgoda", "C"),
    "ZDARZENIE": ("Zdarzenie na stronie", "typ, czas, status zgody", "C"),
    "KOSZYK": ("Koszyk", "porzucony albo zamieniony", "C"),
    "KAMPANIA": ("Kampania", "platforma, źródło, medium", "C"),
    "KOSZT_KAMP": ("Koszt kampanii", "dzień × kampania", "C"),
    "MAGAZYN": ("Magazyn", "", "D"),
    "PRZEWOZNIK": ("Przewoźnik", "", "D"),
    "PLIK": ("Dostarczony plik stanów", "magazyn × dzień", "D"),
    "MIGAWKA": ("Migawka zapasu", "dzień × magazyn × SKU, 23:59", "D"),
    "PRZYJECIE": ("Przyjęcie towaru", "ilość, pełny koszt jednostkowy", "D"),
    "PACZKA": ("Paczka", "daty, koszt, region, obietnica", "D"),
    "W_PACZCE": ("Pozycja w paczce", "część pozycji zamówienia", "D"),
    "SPRAWA": ("Sprawa RMA", "odstąpienie, reklamacja, korekta", "E"),
    "POZ_SPRAWY": ("Pozycja sprawy", "ilość, rozstrzygnięcie, daty", "E"),
    "STATUS_SPR": ("Zmiana statusu sprawy", "historia etapów obsługi", "E"),
    "PRZYCZYNA": ("Przyczyna", "wspólny słownik kodów", "E"),
    "SZTUKA": ("Sztuka", "numer seryjny", "E"),
    "PRZEBIEG": ("Przebieg ładowania", "run_id, liczności", "F"),
    "ODRZUCONY": ("Odrzucony rekord", "źródło, klucz, powód", "F"),
    "KOMPLETNOSC": ("Kompletność źródła", "źródło × kanał: dane do dnia", "F"),
    "KALENDARZ": ("Dzień kalendarza", "dzień roboczy, święto", "F"),
}

# Krawędź: (a, b, liczebność przy a, liczebność przy b, etykieta[, przesunięcie])
# Liczebność przy encji X mówi, ile egzemplarzy X przypada na jeden egzemplarz drugiej strony.
DIAGRAMY = [
    {
        "plik": "00-przeglad.png",
        "tytul": "Model koncepcyjny: przegląd (encje centralne)",
        "obszar": None,
        "wezly": {
            "PRODUKT": (0, 0), "KANAL": (1, 0), "KLIENT": (2, 0), "SESJA": (3, 0),
            "SKU": (0, 1), "ZAMOWIENIE": (2, 1), "SPRAWA": (3, 1),
            "MIGAWKA": (0, 2), "POZYCJA": (1, 2), "PACZKA": (2, 2), "POZ_SPRAWY": (3, 2),
            "MAGAZYN": (0, 3),
        },
        "krawedzie": [
            ("PRODUKT", "SKU", "1", "1..N", "ma warianty"),
            ("KANAL", "ZAMOWIENIE", "1", "0..N", "przyjmuje"),
            ("KLIENT", "ZAMOWIENIE", "0..1", "0..N", "składa"),
            ("SESJA", "ZAMOWIENIE", "0..1", "0..N", "atrybucja"),
            ("ZAMOWIENIE", "POZYCJA", "1", "1..N", "zawiera"),
            ("SKU", "POZYCJA", "1", "0..N", "sprzedany jako"),
            ("SKU", "MIGAWKA", "1", "0..N", "stan dzienny"),
            ("MAGAZYN", "MIGAWKA", "1", "0..N", "raportuje"),
            ("ZAMOWIENIE", "PACZKA", "1", "0..N", "wysłane w"),
            ("ZAMOWIENIE", "SPRAWA", "1", "0..N", "dotyczy"),
            ("SPRAWA", "POZ_SPRAWY", "1", "1..N", "obejmuje"),
        ],
        "trasy": [
            # (a, bok a, b, bok b, punkty pośrednie w jednostkach siatki, liczebność a, liczebność b, etykieta)
            ("POZYCJA", "dol", "POZ_SPRAWY", "dol", [(1, 2.45), (3, 2.45)], "1", "0..N", "zwracana lub reklamowana"),
        ],
        "petle": [],
    },
    {
        "plik": "01-produkt-i-asortyment.png",
        "tytul": "Obszar A: produkt i asortyment",
        "obszar": "A",
        "wezly": {
            "KATEGORIA": (0, 0), "UPRAWNIENIE": (1, 0),
            "MARKA": (0, 1), "PRODUKT": (1, 1),
            "ALIAS_SKU": (0, 2), "SKU": (1, 2), "KOSZT_SKU": (2, 2),
            "SKLADNIK": (0, 3), "CENA_SKU": (2, 3), "KANAL": (3, 3),
        },
        "krawedzie": [
            ("KATEGORIA", "UPRAWNIENIE", "1", "0..N", "daje dostęp"),
            ("KATEGORIA", "PRODUKT", "1", "0..N", "obejmuje"),
            ("MARKA", "PRODUKT", "1", "0..N", "produkuje"),
            ("PRODUKT", "SKU", "1", "1..N", "ma warianty"),
            ("SKU", "ALIAS_SKU", "1", "0..N", "znany jako"),
            ("SKU", "SKLADNIK", "1", "0..N", "zestaw zawiera", -14),
            ("SKU", "SKLADNIK", "1", "0..N", "wchodzi do zestawu", 14),
            ("SKU", "KOSZT_SKU", "1", "0..N", "koszt w czasie"),
            ("SKU", "CENA_SKU", "1", "0..N", "cena w czasie"),
            ("KANAL", "CENA_SKU", "1", "0..N", "cennik kanału"),
        ],
        "trasy": [],
        "petle": [("KATEGORIA", "lewo", "0..1", "0..N", "podkategoria")],
    },
    {
        "plik": "02-sprzedaz.png",
        "tytul": "Obszar B: sprzedaż",
        "obszar": "B",
        "wezly": {
            "PLAN": (0, 0), "KANAL": (1, 0), "KLIENT": (2, 0),
            "PLATNOSC": (0, 1), "ZAMOWIENIE": (1, 1), "STATUS_ZAM": (2, 1),
            "SKU": (0, 2), "POZYCJA": (1, 2), "PROMOCJA": (2, 2),
            "KOREKTA": (1, 3),
        },
        "krawedzie": [
            ("KANAL", "PLAN", "0..1", "0..N", "plan kanału (brak = firma)"),
            ("KANAL", "ZAMOWIENIE", "1", "0..N", "przyjmuje"),
            ("KLIENT", "ZAMOWIENIE", "0..1", "0..N", "składa (gość: nieustalony)"),
            ("ZAMOWIENIE", "PLATNOSC", "1", "0..N", "opłacone przez"),
            ("ZAMOWIENIE", "STATUS_ZAM", "1", "1..N", "przechodzi przez"),
            ("ZAMOWIENIE", "POZYCJA", "1", "1..N", "zawiera"),
            ("SKU", "POZYCJA", "1", "0..N", "sprzedany jako"),
            ("PROMOCJA", "POZYCJA", "0..1", "0..N", "obniża cenę"),
            ("POZYCJA", "KOREKTA", "1", "0..N", "korygowana przez"),
        ],
        "trasy": [],
        "petle": [("POZYCJA", "prawy-dol", "0..1", "0..N", "wymiana za pozycję")],
    },
    {
        "plik": "03-klienci-ruch-marketing.png",
        "tytul": "Obszar C: klienci, ruch na stronie i marketing",
        "obszar": "C",
        "wezly": {
            "KOSZT_KAMP": (0, 0), "KAMPANIA": (1, 0), "KLIENT": (3, 0),
            "ZDARZENIE": (0, 1), "SESJA": (1, 1), "KOSZYK": (2, 1), "ALIAS_KLIENTA": (3, 1),
            "SKU": (0, 2), "ZAMOWIENIE": (2, 2),
        },
        "krawedzie": [
            ("KAMPANIA", "KOSZT_KAMP", "1", "0..N", "kosztuje"),
            ("KAMPANIA", "SESJA", "0..1", "0..N", "przyprowadza"),
            ("SESJA", "ZDARZENIE", "1", "1..N", "składa się z"),
            ("SKU", "ZDARZENIE", "0..1", "0..N", "dotyczy"),
            ("SESJA", "KOSZYK", "1", "0..N", "tworzy"),
            ("SESJA", "ZAMOWIENIE", "0..1", "0..N", "atrybucja"),
            ("KOSZYK", "ZAMOWIENIE", "0..1", "0..1", "kończy się"),
            ("KLIENT", "ALIAS_KLIENTA", "1", "1..N", "rozpoznawany po"),
        ],
        "trasy": [],
        "petle": [],
    },
    {
        "plik": "04-magazyn-i-logistyka.png",
        "tytul": "Obszar D: magazyn i logistyka",
        "obszar": "D",
        "wezly": {
            "PLIK": (0, 0), "MAGAZYN": (1, 0), "PRZEWOZNIK": (2, 0),
            "MIGAWKA": (0, 1), "PRZYJECIE": (1, 1), "PACZKA": (2, 1), "ZAMOWIENIE": (3, 1),
            "SKU": (0, 2), "W_PACZCE": (2, 2), "POZYCJA": (3, 2),
        },
        "krawedzie": [
            ("MAGAZYN", "PLIK", "1", "0..N", "przysyła"),
            ("PLIK", "MIGAWKA", "1", "0..N", "zawiera"),
            ("MAGAZYN", "MIGAWKA", "1", "0..N", "raportuje"),
            ("MAGAZYN", "PRZYJECIE", "1", "0..N", "przyjmuje"),
            ("MAGAZYN", "PACZKA", "1", "0..N", "wysyła"),
            ("SKU", "MIGAWKA", "1", "0..N", "stan dzienny"),
            ("SKU", "PRZYJECIE", "1", "0..N", "dostawa"),
            ("PRZEWOZNIK", "PACZKA", "1", "0..N", "doręcza"),
            ("ZAMOWIENIE", "PACZKA", "1", "0..N", "wysłane w"),
            ("PACZKA", "W_PACZCE", "1", "1..N", "zawiera"),
            ("POZYCJA", "W_PACZCE", "1", "0..N", "wysłana w części"),
        ],
        "trasy": [],
        "petle": [],
    },
    {
        "plik": "05-zwroty-i-reklamacje.png",
        "tytul": "Obszar E: zwroty i reklamacje",
        "obszar": "E",
        "wezly": {
            "ZAMOWIENIE": (0, 0), "SPRAWA": (1, 0), "STATUS_SPR": (2, 0),
            "POZYCJA": (0, 1), "POZ_SPRAWY": (1, 1), "PRZYCZYNA": (2, 1),
            "SZTUKA": (0, 2), "KOREKTA": (1, 2),
            "SKU": (0, 3),
        },
        "krawedzie": [
            ("ZAMOWIENIE", "SPRAWA", "1", "0..N", "dotyczy", -14),
            ("SPRAWA", "ZAMOWIENIE", "0..1", "0..N", "wymiana (0 zł)", 14),
            ("SPRAWA", "STATUS_SPR", "1", "1..N", "przechodzi przez"),
            ("SPRAWA", "POZ_SPRAWY", "1", "1..N", "obejmuje"),
            ("POZYCJA", "POZ_SPRAWY", "1", "0..N", "zwracana"),
            ("PRZYCZYNA", "POZ_SPRAWY", "0..1", "0..N", "zgłoszona", -14),
            ("PRZYCZYNA", "POZ_SPRAWY", "0..1", "0..N", "zweryfikowana", 14),
            ("POZYCJA", "SZTUKA", "0..1", "0..N", "sprzedana w"),
            ("SKU", "SZTUKA", "1", "0..N", "egzemplarz"),
            ("SZTUKA", "POZ_SPRAWY", "0..1", "0..N", "dotyczy sztuki"),
            ("POZ_SPRAWY", "KOREKTA", "0..1", "0..1", "daje korektę"),
        ],
        "trasy": [],
        "petle": [],
    },
    {
        "plik": "06-ladowanie-i-dane-wspolne.png",
        "tytul": "Obszar F: ładowanie danych i dane wspólne",
        "obszar": "F",
        "wezly": {
            "PRZEBIEG": (0, 0), "ODRZUCONY": (1, 0), "KALENDARZ": (3, 0),
            "PLIK": (0, 1), "KOMPLETNOSC": (1, 1), "KANAL": (2, 1),
        },
        "krawedzie": [
            ("PRZEBIEG", "ODRZUCONY", "1", "0..N", "odrzucił"),
            ("PRZEBIEG", "PLIK", "1", "0..N", "wczytał"),
            ("KANAL", "KOMPLETNOSC", "0..1", "0..N", "dla kanału"),
        ],
        "trasy": [],
        "petle": [],
    },
]


def center(col: float, row: float) -> tuple[float, float]:
    return MARGIN_X + BOX_W / 2 + col * COL, TOP + BOX_H / 2 + row * ROW


def box_rect(col: float, row: float) -> tuple[float, float, float, float]:
    cx, cy = center(col, row)
    return cx - BOX_W / 2, cy - BOX_H / 2, cx + BOX_W / 2, cy + BOX_H / 2


def sc(v):
    return [x * S for x in v] if isinstance(v, (list, tuple)) else v * S


def clip(rect, inside, outside):
    """Punkt na brzegu prostokąta na odcinku od punktu wewnątrz do punktu na zewnątrz."""
    x0, y0, x1, y1 = rect
    (ax, ay), (bx, by) = inside, outside
    dx, dy = bx - ax, by - ay
    ts = []
    if dx:
        ts += [(x0 - ax) / dx, (x1 - ax) / dx]
    if dy:
        ts += [(y0 - ay) / dy, (y1 - ay) / dy]
    best = 1.0
    for t in ts:
        if 0 < t <= 1:
            px, py = ax + t * dx, ay + t * dy
            if x0 - 0.5 <= px <= x1 + 0.5 and y0 - 0.5 <= py <= y1 + 0.5:
                best = min(best, t)
    return ax + best * dx, ay + best * dy


def line(d, p, q, width=2, fill=LINE):
    d.line([*sc(p), *sc(q)], fill=fill, width=width * S)


def marker(d, p, toward, card):
    """Symbol liczebności przy punkcie p (na brzegu encji), linia biegnie w stronę toward."""
    ux, uy = toward[0] - p[0], toward[1] - p[1]
    n = math.hypot(ux, uy) or 1
    ux, uy = ux / n, uy / n
    nx, ny = -uy, ux
    w = 9

    def at(dist, side=0.0):
        return p[0] + ux * dist + nx * side, p[1] + uy * dist + ny * side

    def bar(dist):
        line(d, at(dist, -w), at(dist, w))

    def circle(dist):
        cx, cy = at(dist)
        r = 6
        d.ellipse(sc((cx - r, cy - r, cx + r, cy + r)), outline=LINE, fill="white", width=2 * S)

    def crow():
        tip = at(16)
        line(d, tip, at(0, -w))
        line(d, tip, at(0, w))
        line(d, tip, at(0))

    if card == "1":
        bar(10)
        bar(17)
    elif card == "0..1":
        bar(10)
        circle(24)
    elif card == "1..N":
        crow()
        bar(22)
    elif card == "0..N":
        crow()
        circle(27)
    else:
        raise ValueError(card)


def wrap(text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if fnt.getlength(trial) <= max_w * S or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def label(d, pos, text, max_w=150):
    lines = wrap(text, F_EDGE, max_w)
    lh = F_EDGE.size * 1.2
    width = max(F_EDGE.getlength(l) for l in lines)
    height = lh * len(lines)
    x, y = pos[0] * S, pos[1] * S
    pad = 4 * S
    d.rounded_rectangle((x - width / 2 - pad, y - height / 2 - pad / 2, x + width / 2 + pad, y + height / 2 + pad / 2),
                        radius=4 * S, fill="white")
    for i, l in enumerate(lines):
        d.text((x - F_EDGE.getlength(l) / 2, y - height / 2 + i * lh), l, font=F_EDGE, fill=MUTED)


def dashed_rect(d, rect, color, dash=10, gap=6, width=2):
    x0, y0, x1, y1 = rect
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        length = math.hypot(bx - ax, by - ay)
        t = 0.0
        while t < length:
            e = min(t + dash, length)
            line(d, (ax + (bx - ax) * t / length, ay + (by - ay) * t / length),
                 (ax + (bx - ax) * e / length, ay + (by - ay) * e / length), width=width, fill=color)
            t = e + gap


def draw_box(d, ent_id, col, row, diagram_area):
    name, note, area = ENCJE[ent_id]
    fill, border = AREAS[area][1], AREAS[area][2]
    rect = box_rect(col, row)
    ghost = diagram_area is not None and area != diagram_area
    if ghost:
        d.rounded_rectangle(sc(rect), radius=8 * S, fill="white")
        dashed_rect(d, rect, border)
        note = f"z obszaru {area}: {AREAS[area][0].split(',')[0].lower()}"
    else:
        d.rounded_rectangle(sc(rect), radius=8 * S, fill=fill, outline=border, width=2 * S)
    x0, y0, x1, y1 = rect
    cx = (x0 + x1) / 2
    note_lines = wrap(note, F_NOTE, BOX_W - 20) if note else []
    total = F_BOX.size * 1.25 + len(note_lines) * F_NOTE.size * 1.2
    y = (y0 + y1) / 2 * S - total / 2
    d.text((cx * S - F_BOX.getlength(name) / 2, y), name, font=F_BOX, fill=TEXT if not ghost else MUTED)
    y += F_BOX.size * 1.25
    for l in note_lines:
        d.text((cx * S - F_NOTE.getlength(l) / 2, y), l, font=F_NOTE, fill=MUTED)
        y += F_NOTE.size * 1.2


def side_point(col, row, side, frac=0.5):
    x0, y0, x1, y1 = box_rect(col, row)
    return {
        "dol": (x0 + (x1 - x0) * frac, y1),
        "gora": (x0 + (x1 - x0) * frac, y0),
        "lewo": (x0, y0 + (y1 - y0) * frac),
        "prawo": (x1, y0 + (y1 - y0) * frac),
    }[side]


def render(diag):
    nodes = diag["wezly"]
    max_c = max(c for c, _ in nodes.values())
    max_r = max(r for _, r in nodes.values())
    width = MARGIN_X * 2 + BOX_W + max_c * COL
    height = TOP + BOX_H + max_r * ROW + BOTTOM_PAD + LEGEND_H
    img = Image.new("RGB", (int(width * S), int(height * S)), "white")
    d = ImageDraw.Draw(img)

    d.text((40 * S, 28 * S), diag["tytul"], font=F_TITLE, fill=TEXT)
    d.text((40 * S, 68 * S), "GadgetBox · GB-09 · etap 2: model koncepcyjny (bez typów i kluczy) · "
           "liczebność w notacji kurzej łapki", font=F_SUB, fill=MUTED)

    pending_labels = []

    for a, b, ca, cb, text, *rest in diag["krawedzie"]:
        off = rest[0] if rest else 0
        pa, pb = center(*nodes[a]), center(*nodes[b])
        # kierunek przesunięcia liczony dla uporządkowanej pary, żeby krawędzie A→B i B→A się nie nakładały
        qa, qb = (pa, pb) if a < b else (pb, pa)
        dx, dy = qb[0] - qa[0], qb[1] - qa[1]
        n = math.hypot(dx, dy)
        nx, ny = -dy / n * off, dx / n * off
        pa2, pb2 = (pa[0] + nx, pa[1] + ny), (pb[0] + nx, pb[1] + ny)
        ea = clip(box_rect(*nodes[a]), pa2, pb2)
        eb = clip(box_rect(*nodes[b]), pb2, pa2)
        line(d, ea, eb)
        marker(d, ea, eb, ca)
        marker(d, eb, ea, cb)
        mid = ((ea[0] + eb[0]) / 2, (ea[1] + eb[1]) / 2)
        if off:
            mid = (mid[0] + nx * 1.6, mid[1] + ny * 1.6)
        room = abs(eb[0] - ea[0]) - 80 if abs(eb[0] - ea[0]) > abs(eb[1] - ea[1]) else 150
        pending_labels.append((mid, text, max(70, min(150, room))))

    for a, sa, b, sb, via, ca, cb, text in diag["trasy"]:
        pts = [side_point(*nodes[a], sa)] + [center(c, r) for c, r in via] + [side_point(*nodes[b], sb)]
        for p, q in zip(pts, pts[1:]):
            line(d, p, q)
        marker(d, pts[0], pts[1], ca)
        marker(d, pts[-1], pts[-2], cb)
        longest = max(zip(pts, pts[1:]), key=lambda s: math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]))
        pending_labels.append((((longest[0][0] + longest[1][0]) / 2, (longest[0][1] + longest[1][1]) / 2), text, 150))

    for ent, where, ca, cb, text in diag["petle"]:
        x0, y0, x1, y1 = box_rect(*nodes[ent])
        out = 56
        if where == "lewo":
            p_start, p_end = (x0, y0 + BOX_H * 0.22), (x0, y0 + BOX_H * 0.78)
            pts = [p_start, (x0 - out, p_start[1]), (x0 - out, p_end[1]), p_end]
            lab = (x0 - out - 58, (y0 + y1) / 2)
        else:  # prawy-dol
            p_start, p_end = (x1, y0 + BOX_H * 0.85), (x0 + BOX_W * 0.78, y1)
            pts = [p_start, (x1 + out, p_start[1]), (x1 + out, y1 + out), (p_end[0], y1 + out), p_end]
            lab = (x1 + out + 72, y1 + out)
        for p, q in zip(pts, pts[1:]):
            line(d, p, q)
        marker(d, pts[0], pts[1], ca)
        marker(d, pts[-1], pts[-2], cb)
        pending_labels.append((lab, text, 120))

    for ent, (c, r) in nodes.items():
        draw_box(d, ent, c, r, diag["obszar"])

    for pos, text, max_w in pending_labels:
        label(d, pos, text, max_w)

    # Legenda
    ly = height - LEGEND_H + 10
    d.line(sc((40, ly - 10, width - 40, ly - 10)), fill=(223, 225, 230), width=S)
    x = 40
    for card, txt in (("1", "dokładnie jeden"), ("0..1", "zero lub jeden"),
                      ("1..N", "jeden lub wiele"), ("0..N", "zero lub wiele")):
        p, q = (x + 70, ly + 22), (x, ly + 22)
        line(d, q, p)
        marker(d, p, q, card)
        d.text(((x + 82) * S, (ly + 12) * S), txt, font=F_LEG, fill=TEXT)
        x += 82 + F_LEG.getlength(txt) / S + 40
    if diag["obszar"] is not None:
        gx = x
        dashed_rect(d, (gx, ly + 8, gx + 46, ly + 36), MUTED)
        d.text(((gx + 56) * S, (ly + 12) * S), "encja z innego obszaru", font=F_LEG, fill=TEXT)
    y2 = ly + 52
    if diag["obszar"] is None:
        x = 40
        for key, (name, fill, border) in AREAS.items():
            d.rounded_rectangle(sc((x, y2, x + 26, y2 + 20)), radius=4 * S, fill=fill, outline=border, width=2 * S)
            txt = f"{key}: {name}"
            d.text(((x + 34) * S, (y2 + 1) * S), txt, font=F_LEG, fill=TEXT)
            x += 34 + F_LEG.getlength(txt) / S + 26
    else:
        d.text((40 * S, y2 * S), "Liczebność przy encji X: ile egzemplarzy X przypada na jeden egzemplarz "
               "encji po drugiej stronie linii.", font=F_LEG, fill=MUTED)

    img.save(OUT / diag["plik"], optimize=True)
    return OUT / diag["plik"]


if __name__ == "__main__":
    for diag in DIAGRAMY:
        print(render(diag))
