"""Rysuje diagramy architektury GadgetBox (GB-08): C4 kontekst, C4 kontenery, lineage.

Źródłem prawdy są struktury DIAGRAMY poniżej; pliki PNG są z nich generowane.
Uruchomienie (wymaga Pillow: pip install pillow):

    python docs/architecture/diagramy/rysuj_architekture.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
S = 2  # skala rysunku (ostrość)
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
F_TAG = font("segoeuii.ttf", 12)
F_TEXT = font("segoeui.ttf", 13)
F_EDGE = font("segoeuii.ttf", 13)
F_FRAME = font("segoeuib.ttf", 14)

TEXT = (23, 43, 77)
MUTED = (80, 95, 121)
LINE = (66, 82, 110)
WHITE = (255, 255, 255)

# rodzaj: (wypełnienie, ramka, kolor tekstu)
STYLE = {
    "osoba": ((222, 235, 255), (7, 71, 166), TEXT),
    "system": ((7, 71, 166), (7, 71, 166), WHITE),
    "zewn": ((244, 245, 247), (66, 82, 110), TEXT),
    "nowy": ((255, 235, 245), (174, 46, 124), TEXT),
    "gen": ((255, 250, 230), (172, 107, 8), TEXT),
    "strefa": ((227, 252, 239), (0, 102, 68), TEXT),
    "proces": ((234, 230, 255), (64, 50, 148), TEXT),
    "blad": ((255, 235, 230), (191, 38, 0), TEXT),
    "notatka": ((255, 255, 255), (165, 173, 186), TEXT),
}


def sc(v):
    return v * S


def wrap(text: str, fnt, max_w: float) -> list[str]:
    out: list[str] = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if fnt.getlength(trial) <= sc(max_w) or not cur:
                cur = trial
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


def line_h(fnt) -> float:
    a, d = fnt.getmetrics()
    return (a + d) / S + 1


def dashed_line(d, p, q, fill, width=2, dash=9, gap=6):
    (x1, y1), (x2, y2) = p, q
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    if length == 0:
        return
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    pos = 0.0
    while pos < length:
        end = min(pos + dash, length)
        d.line([sc(x1 + ux * pos), sc(y1 + uy * pos), sc(x1 + ux * end), sc(y1 + uy * end)],
               fill=fill, width=sc(width))
        pos = end + gap


def dashed_rect(d, rect, color, width=2):
    x1, y1, x2, y2 = rect
    for p, q in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
        dashed_line(d, p, q, color, width)


def draw_node(d, n):
    fill, border, color = STYLE[n["rodzaj"]]
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    rect = [sc(x), sc(y), sc(x + w), sc(y + h)]
    d.rounded_rectangle(rect, radius=sc(10), fill=fill, outline=border, width=sc(2))
    if n.get("przerywana"):
        d.rounded_rectangle(rect, radius=sc(10), fill=fill)
        dashed_rect(d, (x, y, x + w, y + h), border)
    rows = [(F_BOX, n["tytul"])]
    if n.get("tag"):
        rows.append((F_TAG, n["tag"]))
    for t in n.get("linie", []):
        rows.append((F_TEXT, t))
    wrapped = [(f, part) for f, t in rows for part in wrap(t, f, w - 20)]
    total = sum(line_h(f) for f, _ in wrapped)
    cy = y + (h - total) / 2 if n.get("srodek", True) else y + 10
    for f, t in wrapped:
        tw = f.getlength(t) / S
        d.text((sc(x + (w - tw) / 2), sc(cy)), t, font=f, fill=color)
        cy += line_h(f)


def draw_frame(d, fr):
    x, y, w, h = fr["x"], fr["y"], fr["w"], fr["h"]
    d.rounded_rectangle([sc(x), sc(y), sc(x + w), sc(y + h)], radius=sc(14), fill=(250, 251, 252))
    dashed_rect(d, (x, y, x + w, y + h), LINE)
    d.text((sc(x + 14), sc(y + 8)), fr["tytul"], font=F_FRAME, fill=MUTED)


def port(n, side, frac=0.5):
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    return {
        "l": (x, y + h * frac),
        "r": (x + w, y + h * frac),
        "t": (x + w * frac, y),
        "b": (x + w * frac, y + h),
    }[side]


def arrow_head(d, p, q, fill):
    (x1, y1), (x2, y2) = p, q
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    size, half = 13, 6
    bx, by = x2 - ux * size, y2 - uy * size
    pts = [(x2, y2), (bx - uy * half, by + ux * half), (bx + uy * half, by - ux * half)]
    d.polygon([(sc(a), sc(b)) for a, b in pts], fill=fill)


def draw_label(d, anchor, text, max_w, where):
    lines = wrap(text, F_EDGE, max_w)
    lh = line_h(F_EDGE)
    tw = max(F_EDGE.getlength(t) for t in lines) / S
    th = lh * len(lines)
    ax, ay = anchor
    if where == "nad":
        x0, y0 = ax - tw / 2, ay - th - 6
    elif where == "pod":
        x0, y0 = ax - tw / 2, ay + 6
    elif where == "prawo":
        x0, y0 = ax + 10, ay - th / 2
    elif where == "lewo":
        x0, y0 = ax - tw - 10, ay - th / 2
    else:  # na linii
        x0, y0 = ax - tw / 2, ay - th / 2
    d.rectangle([sc(x0 - 4), sc(y0 - 2), sc(x0 + tw + 4), sc(y0 + th + 1)], fill=WHITE)
    for i, t in enumerate(lines):
        lw = F_EDGE.getlength(t) / S
        lx = x0 + (tw - lw) / 2 if where in ("nad", "pod", "srodek") else (x0 if where == "prawo" else x0 + tw - lw)
        d.text((sc(lx), sc(y0 + i * lh)), t, font=F_EDGE, fill=MUTED)


def draw_edge(d, nodes, e):
    a, b = nodes[e["z"]], nodes[e["do"]]
    pts = [port(a, *e.get("start", ("r",)))]
    pts += e.get("przez", [])
    pts.append(port(b, *e.get("koniec", ("l",))))
    color = e.get("kolor", LINE)
    for p, q in zip(pts, pts[1:]):
        if e.get("przerywana"):
            dashed_line(d, p, q, color)
        else:
            d.line([sc(p[0]), sc(p[1]), sc(q[0]), sc(q[1])], fill=color, width=sc(2))
    if e.get("grot", True):
        arrow_head(d, pts[-2], pts[-1], color)
    if e.get("etykieta"):
        seg = e.get("odcinek", 0)
        p, q = pts[seg], pts[seg + 1]
        t = e.get("t", 0.5)
        anchor = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        where = e.get("gdzie", "nad" if abs(q[1] - p[1]) < abs(q[0] - p[0]) else "prawo")
        draw_label(d, anchor, e["etykieta"], e.get("szer", 200), where)


def render(diag):
    w, h = diag["rozmiar"]
    img = Image.new("RGB", (sc(w), sc(h)), WHITE)
    d = ImageDraw.Draw(img)
    d.text((sc(40), sc(28)), diag["tytul"], font=F_TITLE, fill=TEXT)
    d.text((sc(40), sc(66)), diag["podtytul"], font=F_SUB, fill=MUTED)
    for fr in diag.get("ramki", []):
        draw_frame(d, fr)
    nodes = diag["wezly"]
    for e in diag["krawedzie"]:
        draw_edge(d, nodes, e)
    for n in nodes.values():
        draw_node(d, n)
    # legenda
    lx, ly = 40, h - 46
    for rodzaj, opis in diag["legenda"]:
        fill, border, _ = STYLE[rodzaj]
        d.rounded_rectangle([sc(lx), sc(ly), sc(lx + 26), sc(ly + 18)], radius=sc(4), fill=fill,
                            outline=border, width=sc(2))
        d.text((sc(lx + 34), sc(ly)), opis, font=F_TEXT, fill=MUTED)
        lx += 34 + F_TEXT.getlength(opis) / S + 30
    img.save(OUT / diag["plik"], optimize=True)
    print("zapisano", diag["plik"])


def node(x, y, w, h, tytul, rodzaj, tag="", linie=(), **kw):
    return {"x": x, "y": y, "w": w, "h": h, "tytul": tytul, "rodzaj": rodzaj, "tag": tag,
            "linie": list(linie), **kw}


# ---------------------------------------------------------------- C4 kontekst
SRC_X, SRC_W, SRC_H, SRC_Y0, SRC_DY = 40, 300, 84, 130, 116
GB_X, GB_W = 820, 280
USR_X, USR_W, USR_H = 1500, 300, 84

zrodla = [
    ("sklep", "Sklep internetowy", "[system zewnętrzny · baza relacyjna]", "zewn",
     "klienci i konta, oferty (kody SKU sklepu), ceny, promocje, zamówienia, pozycje, płatności, statusy · SQL"),
    ("mp", "Marketplace", "[system zewnętrzny · baza relacyjna]", "zewn",
     "loginy klientów, oferty, zamówienia, pozycje z prowizją, płatności, statusy · SQL"),
    ("erp", "ERP / WMS", "[system zewnętrzny]", "zewn",
     "katalog (kategorie, marki, produkty, SKU, zestawy, EAN), stany dzienne, przyjęcia z kosztem, paczki z pozycjami · CSV"),
    ("www", "Analityka WWW", "[system zewnętrzny]", "zewn",
     "sesje, zdarzenia ze statusem zgody, koszyki, kampanie (źródło, medium) · JSON"),
    ("reklama", "Platformy reklamowe", "[system zewnętrzny · nowy, K-18]", "nowy",
     "koszt netto kampanii: dzień × kampania · CSV"),
    ("przew", "Przewoźnicy", "[system zewnętrzny · API]", "zewn",
     "paczki: przewoźnik, wysyłka, doręczenie, obiecany termin, region, koszt · JSON"),
    ("rma", "System RMA", "[system zewnętrzny]", "zewn",
     "sprawy, pozycje spraw, przyczyny, historia statusów, numery seryjne · tabele"),
    ("plan", "Plan finansowy", "[plik działu finansów]", "zewn",
     "plan netto PLN: miesiąc × kanał (lub firma) × wersja · tabela"),
]
uzytkownicy = [
    ("zar", "Zarząd", "INT-01", "sprzedaż, marża, plan, YoY, zwroty"),
    ("cm", "Category manager", "INT-02", "ranking, ABC, marża i zwroty według SKU (tylko własne kategorie, RLS)"),
    ("mkt", "Marketing i e-commerce", "INT-03", "konwersja, lejek, CAC i ROAS (bez kosztu zakupu i marży netto)"),
    ("mag", "Magazyn i logistyka", "INT-04", "stany, braki, dni zapasu, zalegające, terminowość"),
    ("obs", "Obsługa klienta i reklamacje", "INT-05", "wskaźniki zwrotów i reklamacji, przyczyny, sprawy (bez danych osobowych)"),
    ("fin", "Finanse", "INT-06", "sprzedaż netto vs plan, marża, korekty, rentowność, uzgodnienie ze źródłem"),
]
ctx_nodes = {}
ctx_edges = []
top, bottom = SRC_Y0, SRC_Y0 + SRC_DY * (len(zrodla) - 1) + SRC_H
ctx_nodes["gb"] = node(GB_X, top, GB_W, bottom - top, "GadgetBox Analityka", "system", "[system, który budujemy]",
                       ["hurtownia PostgreSQL 17", "strefy staging → core → mart", "raporty BI", "",
                        "tylko odczyt źródeł", "dane osobowe tylko w staging", "odświeżanie raz dziennie"])
for i, (nid, tyt, tag, rodzaj, opis) in enumerate(zrodla):
    y = SRC_Y0 + i * SRC_DY
    ctx_nodes[nid] = node(SRC_X, y, SRC_W, SRC_H, tyt, rodzaj, tag)
    frac = (y + SRC_H / 2 - top) / (bottom - top)
    ctx_edges.append({"z": nid, "do": "gb", "koniec": ("l", frac), "etykieta": opis, "szer": 465})
u_dy = (bottom - top - USR_H) / (len(uzytkownicy) - 1)
for i, (nid, tyt, tag, opis) in enumerate(uzytkownicy):
    y = top + i * u_dy
    ctx_nodes[nid] = node(USR_X, y, USR_W, USR_H, tyt, "osoba", f"[osoba · {tag}]")
    frac = (y + USR_H / 2 - top) / (bottom - top)
    ctx_edges.append({"z": "gb", "do": nid, "start": ("r", frac), "etykieta": opis, "szer": 370})

C4_KONTEKST = {
    "plik": "c4-kontekst.png",
    "tytul": "C4 · poziom 1: kontekst systemu GadgetBox",
    "podtytul": "Skąd pochodzą dane i kto korzysta z raportów. Źródła w projekcie zastępują generatory GB-10–GB-12 (dane syntetyczne).",
    "rozmiar": (1840, bottom + 90),
    "wezly": ctx_nodes,
    "krawedzie": ctx_edges,
    "legenda": [("system", "budowany system"), ("zewn", "system źródłowy"),
                ("nowy", "źródło dodane w etapie 3"), ("osoba", "użytkownik (rola biznesowa)")],
}

# ---------------------------------------------------------------- C4 kontenery
GEN_X, GEN_W = 40, 240
SRCF_X, SRCF_W, SRCF_H, SRCF_Y0, SRCF_DY = 600, 290, 86, 130, 108
ETL_X, ETL_W = 980, 230
PG_X, PG_W = 1400, 400
Z_X, Z_W, Z_H = 1430, 340, 150
BI_X, BI_W = 1950, 250

pliki = [
    ("p_rel", "Relacyjne źródło", "[baza · sklep + marketplace]", ["klienci, oferty, ceny, promocje, zamówienia, pozycje, płatności, statusy"], "SQL"),
    ("p_erp", "ERP / WMS", "[pliki CSV]", ["katalog SKU, stany dzienne, przyjęcia z kosztem, paczki z pozycjami"], "CSV"),
    ("p_www", "Analityka WWW", "[pliki JSON]", ["sesje, zdarzenia, koszyki, kampanie"], "JSON"),
    ("p_prz", "Przewoźnicy", "[pliki JSON z API]", ["paczki: daty, termin, region, koszt"], "JSON"),
    ("p_rek", "Platformy reklamowe", "[plik CSV · K-18]", ["koszt kampanii dziennie"], "CSV"),
    ("p_rma", "RMA i plan", "[tabele]", ["sprawy, pozycje spraw, statusy; plan sprzedaży"], "tabele"),
]
cn = {}
ce = []
for i, (nid, tyt, tag, linie, fmt) in enumerate(pliki):
    y = SRCF_Y0 + i * SRCF_DY
    cn[nid] = node(SRCF_X, y, SRCF_W, SRCF_H, tyt, "nowy" if nid == "p_rek" else "zewn", tag, linie)
etl_top = SRCF_Y0
etl_bot = SRCF_Y0 + SRCF_DY * (len(pliki) - 1) + SRCF_H
cn["etl"] = node(ETL_X, etl_top, ETL_W, etl_bot - etl_top, "Import (ETL)", "proces", "[skrypty ładowania · GB-14, GB-16, GB-18]",
                 ["run_id dla każdego przebiegu", "rejestr dostarczonych plików", "liczności: odczytane = przyjęte + odrzucone",
                  "błąd techniczny → reject_log"])
for i, (nid, _t, _g, _l, fmt) in enumerate(pliki):
    y = SRCF_Y0 + i * SRCF_DY + SRCF_H / 2
    ce.append({"z": nid, "do": "etl", "koniec": ("l", (y - etl_top) / (etl_bot - etl_top)), "etykieta": fmt, "szer": 80})

# Każda strzałka generatora ma podpis: jakie dane trafiają do danego źródła (tabela w c4-container.md).
# (cel, podpis, wyjście z generatora, wejście do źródła, pionowy tor albo None dla linii prostej, podpis nad/pod)
gens = [
    ("g10", "Generator GB-10", ["katalog, klienci, zamówienia, płatności, statusy"], 150, [
        ("p_rel", "klienci, oferty, ceny, promocje, zamówienia, pozycje, płatności, statusy", 0.23, 0.5, None, "nad"),
        ("p_erp", "katalog: kategorie, marki, produkty, SKU, zestawy, EAN", 0.75, 0.3, 300, "nad"),
    ]),
    ("g11", "Generator GB-11", ["zdarzenia WWW, magazyn, koszty, paczki, koszty kampanii"], 395, [
        ("p_erp", "stany dzienne, przyjęcia z kosztem, paczki z pozycjami", 0.2, 0.75, 320, "pod"),
        ("p_www", "sesje, zdarzenia, koszyki, kampanie", 0.4, 0.5, 340, "nad"),
        ("p_prz", "statusy, terminy i koszty paczek", 0.6, 0.5, 330, "nad"),
        ("p_rek", "dzienny koszt kampanii", 0.8, 0.5, 310, "nad"),
    ]),
    ("g12", "Generator GB-12", ["sprawy RMA, plan sprzedaży"], 670, [
        ("p_rma", "sprawy RMA, pozycje spraw, statusy, plan sprzedaży", 0.43, 0.5, None, "nad"),
    ]),
]
for nid, tyt, linie, y, cele in gens:
    cn[nid] = node(GEN_X, y, GEN_W, 100, tyt, "gen", "[skrypt zespołu · ziarno losowania]", linie)
    for cel, podpis, z_frac, do_frac, tor, gdzie in cele:
        e = {"z": nid, "do": cel, "start": ("r", z_frac), "koniec": ("l", do_frac), "kolor": (172, 107, 8),
             "etykieta": podpis, "szer": 220, "gdzie": gdzie}
        if tor is not None:
            y_z = y + 100 * z_frac
            y_do = cn[cel]["y"] + SRCF_H * do_frac
            e["przez"] = [(tor, y_z), (tor, y_do)]
            e["odcinek"] = 2
        ce.append(e)

st_y, co_y, ma_y = 160, 405, 650
cn["stg"] = node(Z_X, st_y, Z_W, Z_H, "staging", "strefa", "[schemat PostgreSQL]",
                 ["dane 1:1 ze źródeł z kluczami źródłowymi i run_id", "load_run, load_count, load_file, reject_log",
                  "jedyne miejsce z danymi osobowymi"])
cn["core"] = node(Z_X, co_y, Z_W, Z_H, "core", "strefa", "[schemat PostgreSQL]",
                  ["dane oczyszczone i powiązane: klucze globalne, aliasy, SCD2, historia statusów, korekty",
                   "kalendarz, kompletność źródeł; klient jako klucz pseudonimizowany"])
cn["mart"] = node(Z_X, ma_y, Z_W, Z_H, "mart", "strefa", "[schemat PostgreSQL]",
                  ["fakty i wymiary o opisanym ziarnie", "mapowanie użytkownik → kategorie (RLS)",
                   "bez danych osobowych"])
cn["bi"] = node(BI_X, ma_y, BI_W, Z_H, "Raport BI", "proces", "[GB-15, GB-24 · narzędzie: ADR-001]",
                ["miary zgodne ze słownikiem GB-04", "RLS kategorii (R-13)"])
cn["git"] = node(BI_X, co_y, BI_W, 110, "Repozytorium Git", "zewn", "[NFR-06]",
                 ["migracje SQL, Uruchom-GadgetBox.ps1, skrypty, model BI"])
ce += [
    {"z": "etl", "do": "stg", "start": ("r", (st_y + 50 - etl_top) / (etl_bot - etl_top)), "koniec": ("l", 50 / Z_H),
     "etykieta": "INSERT jako gb_loader", "szer": 170},
    {"z": "stg", "do": "core", "start": ("b", 0.22), "koniec": ("t", 0.22),
     "etykieta": "gb_transform: walidacja biznesowa, mapowanie SKU i klientów, alokacja rabatu, pseudonimizacja (ADR-006)",
     "szer": 250},
    {"z": "core", "do": "mart", "start": ("b", 0.22), "koniec": ("t", 0.22),
     "etykieta": "gb_transform: fakty, wymiary, data sprzedaży z pierwszej płatności (ADR-003)", "szer": 250},
    {"z": "mart", "do": "bi", "etykieta": "SELECT jako gb_reader", "szer": 140},
    {"z": "git", "do": "core", "start": ("l", 0.5), "koniec": ("r", 0.5), "przerywana": True,
     "etykieta": "migracje", "szer": 120},
    {"z": "git", "do": "bi", "start": ("b", 0.5), "koniec": ("t", 0.5), "przerywana": True,
     "etykieta": "model tekstowy", "szer": 120},
]
C4_KONTENERY = {
    "plik": "c4-kontenery.png",
    "tytul": "C4 · poziom 2: kontenery",
    "podtytul": "Generatory tworzą źródła, import ładuje je do staging, transformacje budują core i mart, raport czyta tylko mart.",
    "rozmiar": (2240, 920),
    "ramki": [{"x": PG_X, "y": 110, "w": PG_W, "h": 720, "tytul": "PostgreSQL 17 · gadgetbox_dev · 127.0.0.1:55432"}],
    "wezly": cn,
    "krawedzie": ce,
    "legenda": [("gen", "generator danych"), ("zewn", "źródło / repozytorium"), ("nowy", "źródło dodane w etapie 3"),
                ("proces", "proces lub narzędzie"), ("strefa", "strefa bazy (ADR-002)")],
}

# ---------------------------------------------------------------- lineage
LX, LW, LH, LY0, LDY = 380, 470, 110, 130, 170
NX, NW = 960, 560
kroki = [
    ("s", "1. Źródło: sklep", "zewn", ["eksport CSV: orders, order_lines, payments, order_status_history"],
     "SKL-000123: złożone 14.10 23:50, opłacone 15.10 00:20; pozycje A 2 × 50 zł i B 1 × 100 zł; rabat koszykowy 20 zł"),
    ("st", "2. staging", "strefa", ["shop_orders, shop_order_lines, shop_payments, shop_order_status_history", "+ run_id, load_file_id, row_no"],
     "kopia 1:1 z typami; 2 pozycje przyjęte, 0 odrzuconych; load_count: odczytane = przyjęte + odrzucone"),
    ("c", "3. core", "strefa", ["sales_order, sales_payment, sales_order_line", "klucz (kanał, numer), SKU przez alias, koszt SCD2"],
     "paid_at = 15.10 00:20 (najwcześniejsza płatność); rabat 10 + 10 zł; line_net_pln 90 + 90 zł; koszt 60 + 60 zł"),
    ("m", "4. mart", "strefa", ["fact_sales_line", "ziarno: pozycja zamówienia"],
     "sale_date_key = 20261015, a nie 14.10; 2 wiersze, paczki nie mnożą wierszy"),
    ("bi", "5. Raport BI", "proces", ["Sprzedaż netto = SUM(line_net_pln)"],
     "180,00 zł; 1 zamówienie; AOV 180,00 zł; marża 60,00 zł (33,33%)"),
]
ln = {}
le = []
role = ["import · gb_loader", "gb_transform", "gb_transform", "gb_reader"]
for i, (nid, tyt, rodzaj, linie, przyklad) in enumerate(kroki):
    y = LY0 + i * LDY
    ln[nid] = node(LX, y, LW, LH, tyt, rodzaj, "", linie)
    ln["n" + nid] = node(NX, y + 12, NW, LH - 24, "Przykład", "notatka", "", [przyklad])
    le.append({"z": nid, "do": "n" + nid, "przerywana": True, "grot": False, "kolor": (165, 173, 186)})
    if i:
        prev = kroki[i - 1][0]
        le.append({"z": prev, "do": nid, "start": ("b", 0.5), "koniec": ("t", 0.5), "etykieta": role[i - 1], "szer": 160})
REJ_Y, REJ_H = LY0 + LDY + LH - 30, 120
ln["rej"] = node(40, REJ_Y, 250, REJ_H, "staging.reject_log", "blad", "", ["run_id, źródło, tabela, klucz, powód"])
for nid, frac, txt, gdzie in (("st", 0.85, "błąd techniczny", "nad"), ("c", 0.2, "błąd biznesowy", "pod")):
    y = LY0 + [k[0] for k in kroki].index(nid) * LDY + frac * LH
    le.append({"z": nid, "do": "rej", "start": ("l", frac), "koniec": ("r", (y - REJ_Y) / REJ_H),
               "kolor": (191, 38, 0), "przerywana": True, "etykieta": txt, "szer": 90, "gdzie": gdzie})
LINEAGE = {
    "plik": "lineage-pozycja-zamowienia.png",
    "tytul": "Lineage: od pozycji zamówienia do kwoty w raporcie",
    "podtytul": "Jedno zamówienie przechodzi przez strefy bazy. Liczby z przykładu da się przeliczyć ręcznie.",
    "rozmiar": (1570, LY0 + LDY * 4 + LH + 100),
    "wezly": ln,
    "krawedzie": le,
    "legenda": [("zewn", "źródło"), ("strefa", "strefa bazy"), ("proces", "raport"), ("blad", "rejestr odrzuceń"),
                ("notatka", "wynik dla przykładu")],
}

DIAGRAMY = [C4_KONTEKST, C4_KONTENERY, LINEAGE]

if __name__ == "__main__":
    for diag in DIAGRAMY:
        render(diag)
