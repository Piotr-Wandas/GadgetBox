#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GadgetBox – generator danych sprzedaży (GB-10).

Generuje powtarzalny (ten sam seed = te same dane) katalog produktów oraz
klientów, zamówienia i pozycje zamówień dla sklepu własnego i marketplace.
Dane są syntetyczne; marki i dane osobowe są zmyślone (domena e-mail example.test).

Użycie:
    python generate_sales.py --preset full   --out out/full
    python generate_sales.py --preset sample --out out/sample
    python generate_sales.py --seed 7 --orders 5000 --out out/moj_test

Wynik w katalogu --out:
    dostawy/<dzień danych>/   dostawy zgodne z kontraktem źródeł (etap 5): shop/, marketplace/, erp/, manifest.json
    testy_negatywne/          dostawy z błędami całego pliku lub dostawy (T-01, T-06, T-07)
    przekazanie/              pliki dla GB-11 i GB-12 (zamówienia do paczek, koszty SKU, sprawy RMA)
    model_wewnetrzny/         model wewnętrzny generatora (tabele znormalizowane, używa ich verify_output.py)
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import hashlib
import json
import math
import os
import sys
import uuid
from zoneinfo import ZoneInfo

import numpy as np

GENERATOR_VERSION = "1.2.0"
TZ = ZoneInfo("Europe/Warsaw")
UTC = dt.timezone.utc
VAT_PCT = 23
FAR = 10 ** 9  # "nigdy" w porządkowych numerach dat

PRESETS = {
    "full": dict(seed=20261201, start="2024-12-01", end="2026-11-30",
                 orders=110000, products=2000, brands=30),
    "sample": dict(seed=20261201, start="2026-08-01", end="2026-11-30",
                   orders=3000, products=240, brands=30),
}

# ----------------------------------------------------------------------------
# Słowniki
# ----------------------------------------------------------------------------
CATEGORIES = [
    (1, "SLU", "Słuchawki"), (2, "LAD", "Ładowarki i powerbanki"),
    (3, "KAB", "Kable i adaptery"), (4, "SMW", "Smartwatche i opaski"),
    (5, "GLO", "Głośniki"), (6, "KOM", "Akcesoria komputerowe"),
    (7, "TEL", "Akcesoria do smartfonów"), (8, "HOM", "Smart home i gadżety"),
]
CAT_PRODUCT_SHARE = [0.14, 0.13, 0.14, 0.08, 0.10, 0.15, 0.16, 0.10]
CAT_DEMAND = [1.0, 1.3, 1.4, 0.6, 0.7, 0.8, 1.2, 0.6]
B2B_CAT_FACTOR = [1.0, 1.3, 1.6, 0.6, 0.5, 1.5, 1.2, 1.0]
CAT_MARGIN = {1: (.22, .40), 2: (.25, .42), 3: (.45, .65), 4: (.15, .28),
              5: (.20, .35), 6: (.20, .38), 7: (.45, .65), 8: (.25, .40)}
RELATED = {1: [7, 3], 2: [3, 7], 3: [2, 7], 4: [4, 2], 5: [2, 3], 6: [3, 7], 7: [3, 2], 8: [3, 2]}

COLORS = [("czarny", "BLK"), ("biały", "WHT"), ("niebieski", "BLU"),
          ("czerwony", "RED"), ("zielony", "GRN"), ("szary", "GRY")]
LEN3 = [("1 m", 1.0), ("2 m", 1.3), ("3 m", 1.6)]

# (nazwa podkategorii, rzeczownik w nazwie produktu, zakres ceny brutto, wariant, sezonowa)
SUBCATS = {
    1: [("Douszne bezprzewodowe", "Słuchawki douszne", (79, 399), "color", False),
        ("Nauszne", "Słuchawki nauszne", (149, 1199), "color", False),
        ("Gamingowe", "Słuchawki gamingowe", (99, 599), "color", False),
        ("Przewodowe", "Słuchawki przewodowe", (19, 149), "color", False)],
    2: [("Ładowarki sieciowe", "Ładowarka sieciowa", (39, 199), [("20 W", 1.0), ("45 W", 1.6), ("65 W", 2.2)], False),
        ("Ładowarki samochodowe", "Ładowarka samochodowa", (29, 129), [("30 W", 1.0), ("60 W", 1.5)], False),
        ("Powerbanki", "Powerbank", (69, 399), [("10000 mAh", 1.0), ("20000 mAh", 1.6), ("30000 mAh", 2.1)], True),
        ("Ładowarki bezprzewodowe", "Ładowarka bezprzewodowa", (49, 249), "color", False)],
    3: [("Kable USB-C", "Kabel USB-C", (19, 99), LEN3, False),
        ("Kable Lightning", "Kabel Lightning", (25, 119), LEN3, False),
        ("Kable HDMI i wideo", "Kabel HDMI", (19, 129), LEN3, False),
        ("Adaptery i przejściówki", "Adapter", (15, 149), "none", False)],
    4: [("Smartwatche", "Smartwatch", (199, 1599), "color", False),
        ("Opaski sportowe", "Opaska sportowa", (99, 499), "color", False),
        ("Paski do zegarków", "Pasek do smartwatcha", (25, 149), "color", False),
        ("Zegarki dziecięce", "Zegarek dziecięcy", (79, 299), "color", False)],
    5: [("Głośniki przenośne", "Głośnik przenośny", (79, 599), "color", True),
        ("Głośniki komputerowe", "Głośniki komputerowe", (59, 449), "color", False),
        ("Soundbary", "Soundbar", (199, 1199), "none", False),
        ("Głośniki smart", "Głośnik smart", (149, 699), "color", False)],
    6: [("Myszki", "Mysz komputerowa", (29, 349), "color", False),
        ("Klawiatury", "Klawiatura", (59, 599), "color", False),
        ("Kamery internetowe", "Kamera internetowa", (79, 499), "none", False),
        ("Huby i stacje dokujące", "Hub USB-C", (49, 399), "none", False),
        ("Podkładki i podstawki", "Podkładka pod mysz", (19, 129), [("S", 1.0), ("L", 1.5)], False)],
    7: [("Etui i pokrowce", "Etui na smartfon", (25, 129), "color", False),
        ("Szkła i folie", "Szkło ochronne", (19, 69), "none", False),
        ("Uchwyty", "Uchwyt na telefon", (29, 149), "color", False),
        ("Karty pamięci", "Karta pamięci microSD", (29, 249), [("64 GB", 1.0), ("128 GB", 1.7), ("256 GB", 2.8)], False)],
    8: [("Żarówki i oświetlenie smart", "Żarówka smart", (29, 129), "none", False),
        ("Gniazdka smart", "Gniazdko smart", (39, 149), "none", False),
        ("Kamery i monitoring", "Kamera monitorująca", (99, 449), "color", False),
        ("Lokalizatory", "Lokalizator", (49, 159), "color", False)],
}

BRAND_NAMES = [
    "Voltix", "Auralis", "Nexora", "Zenbit", "Kodiq", "Linara", "Brightly", "Sonique", "Technofox", "Orbitek",
    "Mintaro", "Ampero", "Cableon", "Wavetone", "Klarix", "Pixelon", "Novabyte", "Skyvolt", "Boltrix", "Echolux",
    "Gadgetia", "Fluxor", "Cobaltio", "Lumeo", "Tavora", "Quantix", "Rivetto", "Sparkon", "Trelio", "Yonder",
]
LINES = ["Pulse", "Nova", "Flex", "Core", "Aero", "Zen", "Volt", "Echo", "Orbit", "Prime", "Spark", "Wave", "Lite", "Max", "Edge"]

FIRST_F = ["Anna", "Maria", "Katarzyna", "Małgorzata", "Agnieszka", "Barbara", "Ewa", "Krystyna", "Magdalena", "Joanna",
           "Monika", "Aleksandra", "Natalia", "Karolina", "Paulina", "Justyna", "Weronika", "Zofia", "Marta", "Dorota"]
FIRST_M = ["Piotr", "Krzysztof", "Andrzej", "Tomasz", "Paweł", "Michał", "Marcin", "Jakub", "Adam", "Łukasz",
           "Mateusz", "Grzegorz", "Rafał", "Dariusz", "Kamil", "Bartosz", "Szymon", "Filip", "Maciej", "Sebastian"]
SURNAMES = [("Nowak", "Nowak"), ("Kowalski", "Kowalska"), ("Wiśniewski", "Wiśniewska"), ("Wójcik", "Wójcik"),
            ("Kowalczyk", "Kowalczyk"), ("Kamiński", "Kamińska"), ("Lewandowski", "Lewandowska"),
            ("Zieliński", "Zielińska"), ("Szymański", "Szymańska"), ("Woźniak", "Woźniak"),
            ("Dąbrowski", "Dąbrowska"), ("Kozłowski", "Kozłowska"), ("Jankowski", "Jankowska"),
            ("Mazur", "Mazur"), ("Kwiatkowski", "Kwiatkowska"), ("Krawczyk", "Krawczyk"),
            ("Piotrowski", "Piotrowska"), ("Grabowski", "Grabowska"), ("Pawłowski", "Pawłowska"),
            ("Michalski", "Michalska"), ("Zając", "Zając"), ("Król", "Król"), ("Wieczorek", "Wieczorek"),
            ("Jabłoński", "Jabłońska"), ("Wróbel", "Wróbel"), ("Majewski", "Majewska"),
            ("Olszewski", "Olszewska"), ("Stępień", "Stępień"), ("Malinowski", "Malinowska"), ("Jaworski", "Jaworska")]
CITIES = [  # miasto, województwo, prefiks kodu pocztowego
    ("Warszawa", "mazowieckie", "00"), ("Kraków", "małopolskie", "30"), ("Łódź", "łódzkie", "90"),
    ("Wrocław", "dolnośląskie", "50"), ("Poznań", "wielkopolskie", "60"), ("Gdańsk", "pomorskie", "80"),
    ("Szczecin", "zachodniopomorskie", "70"), ("Bydgoszcz", "kujawsko-pomorskie", "85"),
    ("Lublin", "lubelskie", "20"), ("Białystok", "podlaskie", "15"), ("Katowice", "śląskie", "40"),
    ("Gdynia", "pomorskie", "81"), ("Częstochowa", "śląskie", "42"), ("Radom", "mazowieckie", "26"),
    ("Rzeszów", "podkarpackie", "35"), ("Toruń", "kujawsko-pomorskie", "87"), ("Kielce", "świętokrzyskie", "25"),
    ("Olsztyn", "warmińsko-mazurskie", "10"), ("Gliwice", "śląskie", "44"), ("Zabrze", "śląskie", "41"),
    ("Opole", "opolskie", "45"), ("Zielona Góra", "lubuskie", "65"), ("Gorzów Wielkopolski", "lubuskie", "66"),
    ("Sosnowiec", "śląskie", "41"), ("Bielsko-Biała", "śląskie", "43"), ("Tychy", "śląskie", "43"),
    ("Płock", "mazowieckie", "09"), ("Elbląg", "warmińsko-mazurskie", "82"), ("Tarnów", "małopolskie", "33"),
    ("Koszalin", "zachodniopomorskie", "75"),
]
CITY_W = np.array([10, 6, 5, 5, 5, 4, 3, 3, 3, 2, 4, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 1, 1, 1, 1], dtype=float)
CITY_W = CITY_W / CITY_W.sum()
STREETS = ["Słoneczna", "Lipowa", "Polna", "Leśna", "Kwiatowa", "Kościuszki", "Mickiewicza", "Sienkiewicza",
           "Piłsudskiego", "Długa", "Krótka", "Ogrodowa", "Parkowa", "Szkolna", "Kolejowa", "Mostowa",
           "Wiejska", "Jasna", "Zielona", "Brzozowa"]
CO_A = ["Alfa", "Beta", "Delta", "Omega", "Terra", "Nova", "Prima", "Optima", "Vector", "Kappa", "Sigma", "Argo"]
CO_B = ["Serwis", "Handel", "Systems", "Tech", "Logistics", "Studio", "Biuro", "Market", "Solutions", "Trade"]
CO_F = ["sp. z o.o.", "S.A.", "sp.j.", "sp. z o.o."]
TRANSLIT = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")

HOUR_W = np.array([0.6, 0.3, 0, 0, 0.2, 0.4, 1, 2, 3.5, 4.5, 5, 5, 5, 4.5, 4.5, 4.5, 4.5, 4.5, 5, 6, 6.5, 6, 4, 2])
HOUR_W = HOUR_W / HOUR_W.sum()  # godziny 2-3 pominięte (zmiana czasu)

MONTH_F = [0.95, 0.88, 0.92, 0.92, 0.95, 0.90, 0.85, 0.95, 1.00, 1.05, 1.10, 1.10]
DOW_F = [1.10, 1.05, 1.00, 1.00, 0.95, 0.85, 1.00]
COMM_RATE = {"allegro": [.08, .07, .11, .07, .08, .08, .11, .09],
             "amazon": [.07, .07, .15, .08, .09, .08, .15, .09]}

EDGE_TAGS_REQUIRED = ["CANCELLED_BEFORE_PAYMENT", "CANCELLED_AFTER_PAYMENT", "EXCHANGE", "GIFT_LINE",
                      "MONTH_BOUNDARY", "B2B_DEFERRED_UNPAID", "BUNDLE", "CTRL_FR01_DISCOUNT",
                      "CTRL_NFR09_TIE", "CTRL_MODELBI", "CTRL_FR02_MONTH_BOUNDARY"]


# ----------------------------------------------------------------------------
# Funkcje pomocnicze
# ----------------------------------------------------------------------------
def money(g: int) -> str:
    sign = "-" if g < 0 else ""
    g = abs(int(g))
    return f"{sign}{g // 100}.{g % 100:02d}"


def net_from_gross(gross_g: int) -> int:
    return int(math.floor(gross_g / (1 + VAT_PCT / 100.0) + 0.5))


def charm(gross_pln: float) -> int:
    """Cena brutto 'psychologiczna' w groszach: xx,99 lub xx9,99."""
    if gross_pln < 100:
        v = math.ceil(gross_pln) - 0.01
    else:
        v = math.ceil(gross_pln / 10.0) * 10 - 0.01
    return int(round(v * 100))


def ean13(prefix12: str) -> str:
    s = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(prefix12))
    return prefix12 + str((10 - s % 10) % 10)


def slug(text: str) -> str:
    return "".join(ch for ch in text.translate(TRANSLIT).lower() if ch.isalnum())


def next_bday(d: dt.date) -> dt.date:
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def add_bdays(d: dt.date, n: int) -> dt.date:
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def black_friday(y: int) -> dt.date:
    nov1 = dt.date(y, 11, 1)
    first_thu = nov1 + dt.timedelta(days=(3 - nov1.weekday()) % 7)
    return first_thu + dt.timedelta(days=21 + 1)


def iso_local(utc_dt: dt.datetime) -> str:
    return utc_dt.astimezone(TZ).isoformat(timespec="seconds")


def local_to_utc(d: dt.date, h: int, mi: int, s: int) -> dt.datetime:
    return dt.datetime(d.year, d.month, d.day, h, mi, s, tzinfo=TZ).astimezone(UTC)


# ----------------------------------------------------------------------------
# Katalog
# ----------------------------------------------------------------------------
def largest_remainder(total: int, shares) -> list:
    raw = [total * s for s in shares]
    base = [int(x) for x in raw]
    rest = total - sum(base)
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - base[i]), i))
    for i in order[:rest]:
        base[i] += 1
    return base


def build_catalog(rng, P):
    start, end = P["start"], P["end"]
    total_days = (end - start).days + 1
    n_brands = P["brands"]
    brand_names = BRAND_NAMES[:n_brands]
    brand_codes = [n[:3].upper() for n in brand_names]
    assert len(set(brand_codes)) == len(brand_codes)
    brand_w = rng.lognormal(0.0, 0.6, n_brands)
    brand_cats = [{i % 8 + 1, (i + 3) % 8 + 1} for i in range(n_brands)]
    pools = {c: [i for i in range(n_brands) if c in brand_cats[i]] for c in range(1, 9)}
    for c in range(1, 9):
        if not pools[c]:
            pools[c] = [c % n_brands]

    subcats = []  # (id, cat_id, name)
    sub_index = {}  # (cat, idx) -> id ; 'Zestawy' -> idx -1
    for c in range(1, 9):
        for k, spec in enumerate(SUBCATS[c]):
            subcats.append((len(subcats) + 1, c, spec[0]))
            sub_index[(c, k)] = len(subcats)
        subcats.append((len(subcats) + 1, c, "Zestawy"))
        sub_index[(c, -1)] = len(subcats)

    n_bundles = int(round(P["products"] * 0.03))
    n_normal = P["products"] - n_bundles
    counts = largest_remainder(n_normal, CAT_PRODUCT_SHARE)

    products, skus = [], []
    used_names, used_ean, used_offer = set(), set(), set()

    def new_ean():
        while True:
            body = "590" + f"{int(rng.integers(0, 10 ** 9)):09d}"
            if body not in used_ean:
                used_ean.add(body)
                return ean13(body)

    def new_offer():
        while True:
            v = str(int(rng.integers(10 ** 9, 10 ** 10)))
            if v not in used_offer:
                used_offer.add(v)
                return v

    def activity():
        if rng.random() < 0.70:
            launch = start - dt.timedelta(days=int(rng.integers(30, 700)))
        else:
            launch = start + dt.timedelta(days=int(rng.integers(0, max(1, total_days - 60))))
        disc = None
        if rng.random() < 0.12:
            cand = start + dt.timedelta(days=int(rng.integers(150, max(151, total_days - 30))))
            if cand > launch + dt.timedelta(days=90) and cand < end:
                disc = cand
        slow = None
        if rng.random() < 0.04:
            slow = start + dt.timedelta(days=int(rng.integers(100, max(101, total_days - 150))))
        return launch, disc, slow

    for ci, cnt in enumerate(counts):
        cat_id = ci + 1
        cat_code = CATEGORIES[ci][1]
        for _ in range(cnt):
            k = int(rng.integers(0, len(SUBCATS[cat_id])))
            sname, ptype, (plo, phi), vkind, seasonal = SUBCATS[cat_id][k]
            pool = pools[cat_id]
            pw = np.array([brand_w[b] for b in pool])
            b = pool[int(rng.choice(len(pool), p=pw / pw.sum()))]
            while True:
                name = f"{ptype} {brand_names[b]} {LINES[int(rng.integers(0, len(LINES)))]} {int(rng.integers(100, 999))}"
                if name not in used_names:
                    used_names.add(name)
                    break
            base_gross = float(math.exp(rng.uniform(math.log(plo), math.log(phi))))
            launch, disc, slow = activity()
            pop = float(rng.lognormal(0.0, 1.1)) * float(brand_w[b]) * CAT_DEMAND[ci]
            pid = len(products) + 1
            products.append(dict(
                product_id=pid, name=name, category_id=cat_id, subcategory_id=sub_index[(cat_id, k)],
                brand_id=b + 1, is_bundle=False, is_seasonal=bool(seasonal and rng.random() < 0.8),
                launch_date=launch, discontinued_date=disc, slowdown_date=slow, pop=pop,
                margin=float(rng.uniform(*CAT_MARGIN[cat_id])), base_gross=base_gross))
            if vkind == "color":
                nv = int(rng.choice([1, 2, 3], p=[.4, .35, .25]))
                idxs = sorted(rng.choice(len(COLORS), size=nv, replace=False).tolist())
                variants = [(COLORS[i][0], COLORS[i][1], 1.0) for i in idxs]
            elif vkind == "none":
                variants = [("standard", "STD", 1.0)]
            else:
                nv = int(rng.choice([1, 2, 3], p=[.2, .4, .4]))
                nv = min(nv, len(vkind))
                variants = [(vkind[i][0], f"S{i + 1}", vkind[i][1]) for i in range(nv)]
            for vi, (vname, vcode, fac) in enumerate(variants):
                skus.append(dict(
                    sku_id=len(skus) + 1, sku_code=f"{cat_code}-{brand_codes[b]}-{pid:05d}-{vcode}",
                    product_id=pid, variant_name=vname, price_factor=fac,
                    ean=new_ean(), ean_previous="", is_bundle=False,
                    listed=bool(rng.random() < 0.82),
                    offer_id="", shop_code=f"GB{len(skus) + 1:06d}",
                    w=[1.0, 0.6, 0.4][vi] * products[-1]["pop"], edge_case=""))

    normal_products = list(products)
    sku_by_product = {}
    for s in skus:
        sku_by_product.setdefault(s["product_id"], []).append(s)
    bundle_components = []
    by_cat = {c: [p for p in normal_products if p["category_id"] == c] for c in range(1, 9)}
    for _ in range(n_bundles):
        anchor = normal_products[int(rng.integers(0, len(normal_products)))]
        comps = [anchor]
        for rc in RELATED[anchor["category_id"]][: int(rng.integers(1, 3))]:
            cand = [p for p in by_cat[rc] if p["product_id"] != anchor["product_id"]]
            if cand:
                comps.append(cand[int(rng.integers(0, len(cand)))])
        launch = max(p["launch_date"] for p in comps) + dt.timedelta(days=int(rng.integers(0, 30)))
        if launch > end - dt.timedelta(days=60):
            launch = max(p["launch_date"] for p in comps)
        discs = [p["discontinued_date"] for p in comps if p["discontinued_date"]]
        disc = min(discs) if discs else None
        if disc and disc <= launch + dt.timedelta(days=30):
            disc = None
            launch = start - dt.timedelta(days=1) if all(p["discontinued_date"] is None for p in comps) else launch
        cat_id = anchor["category_id"]
        pid = len(products) + 1
        name = "Zestaw: " + anchor["name"] + "".join(" + " + c["name"].split(" " + brand_names[c["brand_id"] - 1])[0] for c in comps[1:])
        products.append(dict(
            product_id=pid, name=name, category_id=cat_id, subcategory_id=sub_index[(cat_id, -1)],
            brand_id=anchor["brand_id"], is_bundle=True, is_seasonal=False, launch_date=launch,
            discontinued_date=disc, slowdown_date=None, pop=float(rng.lognormal(0.0, 0.8)) * 0.6,
            margin=0.0, base_gross=0.0))
        sk = dict(sku_id=len(skus) + 1,
                  sku_code=f"{CATEGORIES[cat_id - 1][1]}-{brand_codes[anchor['brand_id'] - 1]}-{pid:05d}-ZST",
                  product_id=pid, variant_name="zestaw", price_factor=1.0, ean="", ean_previous="",
                  is_bundle=True, listed=bool(rng.random() < 0.5), offer_id="",
                  shop_code=f"GB{len(skus) + 1:06d}", w=products[-1]["pop"], edge_case="")
        skus.append(sk)
        for c in comps:
            first_sku = sku_by_product[c["product_id"]][0]
            qty = 2 if (c["category_id"] == 3 and rng.random() < 0.3) else 1
            bundle_components.append((sk["sku_id"], first_sku["sku_id"], qty))

    for s in skus:
        if s["listed"]:
            s["offer_id"] = new_offer()
    normal_skus = [s for s in skus if not s["is_bundle"]]
    for s in normal_skus:
        if rng.random() < 0.01:
            s["ean_previous"] = new_ean()
            s["edge_case"] = "EAN_CHANGED"
    popular = sorted([s for s in normal_skus if products[s["product_id"] - 1]["launch_date"] <= start],
                     key=lambda s: -s["w"])[:300]
    n_missing = min(6, len(popular))
    missing_idx = rng.choice(len(popular), size=n_missing, replace=False) if n_missing else []
    missing_cost = set()
    for i in missing_idx:
        s = popular[int(i)]
        s["edge_case"] = "MISSING_COST"
        missing_cost.add(s["sku_id"])

    price_hist = {}
    ph_rows, ch_rows = [], []
    for s in normal_skus:
        p = products[s["product_id"] - 1]
        m = p["margin"]
        gross0 = charm(p["base_gross"] * s["price_factor"])
        net0 = net_from_gross(gross0)
        cost = net0 * (1 - m) / 100.0  # PLN
        vf = p["launch_date"]
        n_ch = int(rng.poisson(2.0))
        lo = p["launch_date"] + dt.timedelta(days=30)
        hi = end - dt.timedelta(days=10)
        span = (hi - lo).days
        dates = sorted({lo + dt.timedelta(days=int(rng.integers(0, span))) for _ in range(n_ch)}) if span > 5 else []
        prices = [(vf, gross0)]
        costs = [(vf, int(round(cost * 100)))]
        gross = gross0
        for d in dates:
            cost *= math.exp(float(rng.normal(-0.012, 0.07)))
            costs.append((d, int(round(cost * 100))))
            if rng.random() < 0.85:
                gross = charm(cost / (1 - m) * 1.23)
                prices.append((d, gross))
        price_hist[s["sku_id"]] = ([d.toordinal() for d, _ in prices], [g for _, g in prices])
        for i, (d, g) in enumerate(prices):
            vt = prices[i + 1][0] - dt.timedelta(days=1) if i + 1 < len(prices) else None
            ph_rows.append((s["sku_id"], d, vt, g, net_from_gross(g)))
        if s["sku_id"] in missing_cost:
            continue
        for i, (d, c) in enumerate(costs):
            vt = costs[i + 1][0] - dt.timedelta(days=1) if i + 1 < len(costs) else None
            ch_rows.append((s["sku_id"], d, vt, c))

    return dict(brand_names=brand_names, brand_codes=brand_codes, subcats=subcats, products=products,
                skus=skus, bundle_components=bundle_components, price_hist=price_hist,
                price_rows=ph_rows, cost_rows=ch_rows)


# ----------------------------------------------------------------------------
# Promocje i kalendarz
# ----------------------------------------------------------------------------
def build_promotions(rng, P, n_brands):
    start, end = P["start"], P["end"]
    promos = []

    def add(pid, name, ptype, chan, stype, sref, pct, fixed, vf, vt, minq=0):
        if ptype in ("percent_product",) and (vt < start or vf > end):
            return
        promos.append(dict(promo_id=pid, name=name, promo_type=ptype, channel_scope=chan, scope_type=stype,
                           scope_ref=sref, pct=pct, fixed_g=fixed, valid_from=vf, valid_to=vt, min_qty=minq))

    D = dt.timedelta
    for y in range(start.year, end.year + 1):
        bf = black_friday(y)
        add(f"PRM-BW-{y}", f"Black Week {y}", "percent_product", "all", "all", "", 0.15, 0, bf - D(4), bf + D(3))
        add(f"PRM-BF-{y}", f"Black Friday – top oferty {y}", "percent_product", "all", "categories", "1|4|5", 0.25, 0, bf, bf)
        add(f"PRM-XMAS-{y}", f"Wyprzedaż świąteczna {y}", "percent_product", "all", "categories", "1|4|5", 0.10, 0,
            dt.date(y, 12, 1), dt.date(y, 12, 20))
        add(f"PRM-SCHOOL-{y}", f"Powrót do szkoły {y}", "percent_product", "all", "categories", "6", 0.12, 0,
            dt.date(y, 8, 20), dt.date(y, 9, 10))
        add(f"PRM-SPRING-{y}", f"Wiosenna wyprzedaż {y}", "percent_product", "all", "categories", "2|3", 0.10, 0,
            dt.date(y, 3, 15), dt.date(y, 3, 31))
        add(f"PRM-SUMMER-{y}", f"Wakacyjny hit {y}", "percent_product", "all", "categories", "5", 0.10, 0,
            dt.date(y, 6, 20), dt.date(y, 7, 20))
        add(f"PRM-MKT-{y}", f"Kampania marketplace – wiosna {y}", "percent_product", "marketplace", "all", "", 0.12, 0,
            dt.date(y, 5, 10), dt.date(y, 5, 17))
    d = dt.date(start.year, start.month, 1)
    n = 0
    while d <= end:
        for _ in range(2):
            b = int(rng.integers(1, n_brands + 1))
            sd = d + D(int(rng.integers(0, 20)))
            pct = float(rng.choice([0.10, 0.15, 0.20]))
            chan = "shop" if rng.random() < 0.5 else "all"
            n += 1
            add(f"PRM-BRAND-{n:03d}", f"Dni marki (marka {b}) {sd:%Y-%m}", "percent_product", chan, "brand", str(b),
                pct, 0, sd, sd + D(6))
        d = (d.replace(day=28) + D(5)).replace(day=1)
    promos.append(dict(promo_id="CPN-WELCOME10", name="Kupon powitalny 10%", promo_type="coupon_percent", channel_scope="shop",
                       scope_type="order", scope_ref="", pct=0.10, fixed_g=0, valid_from=start, valid_to=end, min_qty=0))
    promos.append(dict(promo_id="CPN-NEWS5", name="Newsletter 5%", promo_type="coupon_percent", channel_scope="shop",
                       scope_type="order", scope_ref="", pct=0.05, fixed_g=0, valid_from=start, valid_to=end, min_qty=0))
    promos.append(dict(promo_id="CPN-KOD20", name="Kod 20 zł brutto (min. 150 zł)", promo_type="coupon_fixed", channel_scope="shop",
                       scope_type="order", scope_ref="", pct=0.0, fixed_g=net_from_gross(2000), valid_from=start, valid_to=end, min_qty=0))
    for pid, pct, q in (("B2B-5", .05, 10), ("B2B-8", .08, 25), ("B2B-12", .12, 50)):
        promos.append(dict(promo_id=pid, name=f"Rabat ilościowy B2B od {q} szt.", promo_type="b2b_volume", channel_scope="shop",
                           scope_type="all", scope_ref="", pct=pct, fixed_g=0, valid_from=start, valid_to=end, min_qty=q))
    promos.append(dict(promo_id="GRATIS", name="Gratis do zamówienia od 250 zł", promo_type="gift", channel_scope="shop",
                       scope_type="order", scope_ref="", pct=1.0, fixed_g=0, valid_from=start, valid_to=end, min_qty=0))
    promos.append(dict(promo_id="EXCHANGE", name="Wymiana reklamowanego towaru (0 zł)", promo_type="exchange", channel_scope="all",
                       scope_type="order", scope_ref="", pct=1.0, fixed_g=0, valid_from=start, valid_to=end, min_qty=0))
    return promos


def day_weights(rng, days):
    n = len(days)
    w = np.zeros(n)
    for i, d in enumerate(days):
        trend = 1.0 + 0.25 * i / 365.0
        f = MONTH_F[d.month - 1] * DOW_F[d.weekday()] * trend
        bf = black_friday(d.year)
        off = (d - bf).days
        if -4 <= off <= -1:
            f *= 1.6
        elif off == 0:
            f *= 3.0
        elif off in (1, 2):
            f *= 1.5
        elif off == 3:
            f *= 2.2
        if d.month == 12:
            if d.day <= 15:
                f *= 1.15
            elif d.day <= 22:
                f *= 1.5
            elif 24 <= d.day <= 26:
                f *= 0.25
            elif d.day >= 27:
                f *= 0.8
        if d.month == 1 and d.day == 1:
            f *= 0.5
        w[i] = f
    w = w * rng.gamma(40.0, 1.0 / 40.0, n)
    return w / w.sum()


def catmonth_matrix():
    M = np.ones((8, 12))

    def setm(c, months, f):
        for m in months:
            M[c - 1][m - 1] = f
    setm(1, [11], 1.3); setm(1, [12], 1.5)
    setm(2, [6, 7, 8], 1.25); setm(2, [11, 12], 1.3)
    setm(4, [11], 1.5); setm(4, [12], 1.8); setm(4, [5], 1.1)
    setm(5, [5, 6, 7, 8], 1.4); setm(5, [12], 1.4)
    setm(6, [8], 1.3); setm(6, [9], 1.4); setm(6, [1], 1.1); setm(6, [11], 1.2)
    setm(7, [9], 1.3); setm(7, [10], 1.2); setm(7, [12], 1.2)
    setm(8, [10, 11, 12], 1.3); setm(8, [1], 1.1)
    return M


# ----------------------------------------------------------------------------
# Zamówienia
# ----------------------------------------------------------------------------
class OrderGen:
    def __init__(self, rng, P, cat, promos, days, counts):
        self.rng, self.P, self.cat, self.promos = rng, P, cat, promos
        self.days, self.counts = days, counts
        self.start, self.end = P["start"], P["end"]
        self.as_of = local_to_utc(self.end, 23, 59, 59)
        sk = cat["skus"]
        pr = cat["products"]
        self.n_sku = len(sk)
        self.sku_cat = np.array([pr[s["product_id"] - 1]["category_id"] for s in sk])
        self.sku_brand = np.array([pr[s["product_id"] - 1]["brand_id"] for s in sk])
        self.sku_w = np.array([s["w"] for s in sk])
        self.sku_listed = np.array([1.0 if s["listed"] else 0.0 for s in sk])
        self.launch = np.array([pr[s["product_id"] - 1]["launch_date"].toordinal() for s in sk])
        self.disc = np.array([pr[s["product_id"] - 1]["discontinued_date"].toordinal()
                              if pr[s["product_id"] - 1]["discontinued_date"] else FAR for s in sk])
        self.slow = np.array([pr[s["product_id"] - 1]["slowdown_date"].toordinal()
                              if pr[s["product_id"] - 1]["slowdown_date"] else FAR for s in sk])
        self.catmonth = catmonth_matrix()
        self.b2b_f = np.array(B2B_CAT_FACTOR)[self.sku_cat - 1]
        self.bundle_comps = {}
        for b, c, q in cat["bundle_components"]:
            self.bundle_comps.setdefault(b, []).append((c, q))
        self.sku_is_bundle = [s["is_bundle"] for s in sk]
        self.price_hist = cat["price_hist"]
        self.mkt_cache = {}
        self.prod_promos = [p for p in promos if p["promo_type"] == "percent_product"]
        self.promo_ids = {p["promo_id"]: p for p in promos}
        self.customers = []
        self.orders = []
        self.guests = []
        self.buyers = []
        self.pool_b2c = []
        self.pool_b2b = []
        self.seq = 0
        self._dayc = {}

    def gross_shop(self, sku_idx, dord):
        if self.sku_is_bundle[sku_idx]:
            tot = 0.0
            for c_sku, q in self.bundle_comps[sku_idx + 1]:
                tot += q * self.gross_shop(c_sku - 1, dord) / 100.0
            return charm(tot * 0.90)
        dates, vals = self.price_hist[sku_idx + 1]
        i = bisect.bisect_right(dates, dord) - 1
        return vals[max(i, 0)]

    def gross_for(self, sku_idx, dord, channel):
        if channel == "shop":
            return self.gross_shop(sku_idx, dord)
        if self.sku_is_bundle[sku_idx]:
            tot = 0.0
            for c_sku, q in self.bundle_comps[sku_idx + 1]:
                tot += q * self.gross_for(c_sku - 1, dord, channel) / 100.0
            return charm(tot * 0.90)
        g = self.gross_shop(sku_idx, dord)
        v = self.mkt_cache.get(g)
        if v is None:
            v = charm(g / 100.0 * 1.03)
            self.mkt_cache[g] = v
        return v

    def day_arrays(self, di):
        if di in self._dayc:
            return self._dayc[di]
        d = self.days[di]
        dord = d.toordinal()
        act = ((self.launch <= dord) & (self.disc > dord)).astype(float)
        pop = self.sku_w * np.where(dord >= self.slow, 0.03, 1.0)
        base = pop * self.catmonth[self.sku_cat - 1, d.month - 1] * act
        pct = {"shop": np.zeros(self.n_sku), "marketplace": np.zeros(self.n_sku)}
        pid = {"shop": np.full(self.n_sku, -1), "marketplace": np.full(self.n_sku, -1)}
        for k, pr in enumerate(self.prod_promos):
            if not (pr["valid_from"] <= d <= pr["valid_to"]):
                continue
            if pr["scope_type"] == "all":
                mask = np.ones(self.n_sku, bool)
            elif pr["scope_type"] == "categories":
                mask = np.isin(self.sku_cat, [int(x) for x in pr["scope_ref"].split("|")])
            else:
                mask = self.sku_brand == int(pr["scope_ref"])
            for ch in ("shop", "marketplace"):
                if pr["channel_scope"] in ("all", ch):
                    upd = mask & (pr["pct"] > pct[ch])
                    pct[ch][upd] = pr["pct"]
                    pid[ch][upd] = k
        w_shop = base * (1 + 4 * pct["shop"])
        w_mkt = base * self.sku_listed * (1 + 4 * pct["marketplace"])
        w_b2b = w_shop * self.b2b_f

        def cum(w):
            c = np.cumsum(w)
            return c / c[-1]
        out = dict(cum_shop=cum(w_shop), cum_mkt=cum(w_mkt), cum_b2b=cum(w_b2b), pct=pct, pid=pid,
                   w_shop=w_shop, base=base)
        self._dayc = {di: out}
        return out

    def addr(self):
        r = self.rng
        ci = int(r.choice(len(CITIES), p=CITY_W))
        city, voi, pre = CITIES[ci]
        street = f"ul. {STREETS[int(r.integers(0, len(STREETS)))]} {int(r.integers(1, 120))}"
        if r.random() < 0.4:
            street += f"/{int(r.integers(1, 80))}"
        return dict(street=street, city=city, postal=f"{pre}-{int(r.integers(0, 1000)):03d}", voi=voi)

    def person(self):
        r = self.rng
        female = r.random() < 0.5
        first = (FIRST_F if female else FIRST_M)[int(r.integers(0, 20))]
        sn = SURNAMES[int(r.integers(0, len(SURNAMES)))]
        last = sn[1] if female else sn[0]
        email = f"{slug(first)}.{slug(last)}{int(r.integers(1, 9999))}@example.test"
        phone = f"+48 000 {int(r.integers(0, 1000)):03d} {int(r.integers(0, 1000)):03d}"
        return dict(first=first, last=last, email=email, phone=phone, **self.addr())

    def company(self):
        r = self.rng
        name = f"{CO_A[int(r.integers(0, len(CO_A)))]} {CO_B[int(r.integers(0, len(CO_B)))]} {CO_F[int(r.integers(0, len(CO_F)))]}"
        base = slug(name.split(" sp")[0].split(" S.A")[0])
        a = self.addr()
        return dict(company=name, nip="999" + f"{int(r.integers(0, 10 ** 7)):07d}",
                    email=f"biuro.{base}{int(r.integers(1, 999))}@example.test",
                    phone=f"+48 000 {int(r.integers(0, 1000)):03d} {int(r.integers(0, 1000)):03d}", **a)

    def new_customer(self, ctype, registered_utc, prehistory):
        r = self.rng
        if ctype == "B2B":
            c = self.company()
            c.update(first="", last="")
        else:
            c = self.person()
            c.update(company="", nip="")
        c.update(customer_id=len(self.customers) + 1, ctype=ctype, registered_utc=registered_utc,
                 consent=bool(r.random() < 0.55), prehistory=prehistory)
        self.customers.append(c)
        return len(self.customers) - 1

    def seed_pool(self):
        r = self.rng
        n_pre_c = int(round(0.06 * self.P["orders"]))
        n_pre_b = int(round(0.004 * self.P["orders"]))
        for kind, n, pool in (("B2C", n_pre_c, self.pool_b2c), ("B2B", n_pre_b, self.pool_b2b)):
            for _ in range(n):
                days_before = int(r.integers(1, 1100))
                reg = local_to_utc(self.start - dt.timedelta(days=days_before), int(r.integers(7, 23)),
                                   int(r.integers(0, 60)), int(r.integers(0, 60)))
                pool.append(self.new_customer(kind, reg, True))

    def lag_seconds(self, method):
        r = self.rng
        if method in ("blik", "karta", "platnosc_marketplace"):
            return int(r.integers(60, 12 * 60))
        if method == "przelew_online":
            return int(r.integers(3 * 60, 180 * 60))
        if method == "przelew_tradycyjny":
            return int(r.integers(10 * 3600, 72 * 3600))
        if method == "przelew_odroczony":
            return int(r.choice([7, 14, 21])) * 86400 + int(r.integers(0, 8 * 3600))
        return None

    def timeline(self, o):
        r = self.rng
        method = o["payment_method"]
        placed = o["placed_utc"]
        paid = None
        cancelled = None
        u = r.random()
        if method == "przelew_tradycyjny":
            p_cb = 0.18
        elif method == "pobranie":
            p_cb = 0.02
        else:
            p_cb = 0.015
        p_ca = 0.0 if method in ("pobranie", "przelew_odroczony") else 0.012
        if u < p_cb:
            cancelled = "before"
        elif u < p_cb + p_ca:
            cancelled = "after"
        placed_l = placed.astimezone(TZ)
        r.random()
        lag = int(r.choice([1, 2, 3], p=[.55, .35, .10]))
        if cancelled == "before":
            o["paid_utc"], o["status"] = None, "anulowane"
            o["tags"].append("CANCELLED_BEFORE_PAYMENT")
            return
        if method == "pobranie":
            basis = placed_l
        elif method == "przelew_odroczony":
            basis = placed_l
        else:
            ls = self.lag_seconds(method)
            paid = placed + dt.timedelta(seconds=ls)
            basis = paid.astimezone(TZ)
        d = basis.date()
        if basis.hour >= 14:
            d += dt.timedelta(days=1)
        ship = next_bday(d)
        deliver = add_bdays(ship, lag)
        if method == "pobranie":
            paid = local_to_utc(deliver, int(r.integers(9, 19)), int(r.integers(0, 60)), int(r.integers(0, 60)))
        if method == "przelew_odroczony":
            paid = placed + dt.timedelta(seconds=self.lag_seconds(method))
        if paid is not None and paid > self.as_of:
            paid = None
        if cancelled == "after" and paid is not None:
            o["paid_utc"], o["status"] = paid, "anulowane"
            o["tags"].append("CANCELLED_AFTER_PAYMENT")
            return
        o["paid_utc"] = paid
        if deliver <= self.end:
            status = "doręczone"
        elif ship <= self.end:
            status = "wysłane"
        elif paid is not None:
            status = "opłacone"
        else:
            status = "złożone"
        if paid is None and status in ("wysłane", "doręczone") and method == "przelew_odroczony":
            o["tags"].append("B2B_DEFERRED_UNPAID")
        o["status"] = status
        o["ship_date"], o["deliver_date"] = ship, deliver

    def make_order(self, d, di, placed_utc, arr):
        r = self.rng
        self.seq += 1
        placed_l = placed_utc.astimezone(TZ)
        dord = d.toordinal()
        shop = r.random() < 0.58
        if shop:
            source, channel = "shop", "shop"
            ctype = "B2B" if r.random() < 0.09 else "B2C"
        else:
            source = "allegro" if r.random() < 0.72 else "amazon"
            channel = "marketplace"
            ctype = "B2B" if r.random() < 0.03 else "B2C"
        o = dict(seq=self.seq, source=source, channel=channel, ctype=ctype, order_type="sale", placed_utc=placed_utc,
                 tags=[], items=[], coupon_id="", exchange_for=None)
        guest = False
        first_order = False
        cust = None
        buyer_login = ""
        if channel == "shop":
            if ctype == "B2B":
                pool = self.pool_b2b
                if pool and r.random() < 0.75:
                    cust = pool[int(r.integers(0, len(pool)))]
                else:
                    cust = self.new_customer("B2B", placed_utc - dt.timedelta(minutes=int(r.integers(1, 30))), False)
                    first_order = True
                pool.append(cust)
            else:
                if r.random() < 0.72:
                    pool = self.pool_b2c
                    if pool and r.random() < 0.28:
                        cust = pool[int(r.integers(0, len(pool)))]
                    else:
                        back = 0 if r.random() < 0.75 else int(r.integers(1, 60 * 24))
                        cust = self.new_customer("B2C", placed_utc - dt.timedelta(minutes=int(r.integers(1, 30) + back)), False)
                        first_order = True
                    pool.append(cust)
                else:
                    guest = True
        if cust is not None:
            c = self.customers[cust]
            email = c["email"]
            if ctype == "B2B":
                rec_name = c["company"]
            else:
                rec_name = f"{c['first']} {c['last']}"
            phone = c["phone"]
            a = dict(street=c["street"], city=c["city"], postal=c["postal"], voi=c["voi"])
            if r.random() < 0.15:
                a = self.addr()
        elif guest:
            if self.guests and r.random() < 0.08:
                g = self.guests[int(r.integers(0, len(self.guests)))]
            else:
                g = self.person()
                self.guests.append(g)
            email, rec_name, phone = g["email"], f"{g['first']} {g['last']}", g["phone"]
            a = dict(street=g["street"], city=g["city"], postal=g["postal"], voi=g["voi"])
        else:
            if self.buyers and r.random() < 0.20:
                b = self.buyers[int(r.integers(0, len(self.buyers)))]
            else:
                if self.pool_b2c and r.random() < 0.18:
                    src = self.customers[self.pool_b2c[int(r.integers(0, len(self.pool_b2c)))]]
                    b = dict(first=src["first"], last=src["last"], email=src["email"], phone=src["phone"],
                             street=src["street"], city=src["city"], postal=src["postal"], voi=src["voi"])
                else:
                    b = self.person()
                b["login"] = f"{slug(b['first'])[:3]}{slug(b['last'])[:4]}{int(r.integers(10, 99))}"
                self.buyers.append(b)
            email, rec_name, phone, buyer_login = b["email"], f"{b['first']} {b['last']}", b["phone"], b["login"]
            a = dict(street=b["street"], city=b["city"], postal=b["postal"], voi=b["voi"])
            if ctype == "B2B":
                rec_name = f"{CO_A[int(r.integers(0, len(CO_A)))]} {CO_B[int(r.integers(0, len(CO_B)))]} {CO_F[0]}"
        o.update(customer=cust, is_guest=guest, buyer_login=buyer_login, email=email, rec_name=rec_name, phone=phone, addr=a)

        if channel == "marketplace":
            method = "platnosc_marketplace" if r.random() < 0.85 else "pobranie"
        elif ctype == "B2B":
            method = str(r.choice(["przelew_odroczony", "karta", "przelew_online"], p=[.65, .2, .15]))
        else:
            method = str(r.choice(["blik", "karta", "przelew_online", "pobranie", "przelew_tradycyjny"],
                                  p=[.38, .22, .22, .08, .10]))
        o["payment_method"] = method
        o["delivery_method"] = "kurier" if r.random() < 0.55 else "paczkomat"

        key = "cum_mkt" if channel == "marketplace" else ("cum_b2b" if ctype == "B2B" else "cum_shop")
        cum = arr[key]
        if ctype == "B2B":
            nl = min(8, 2 + int(r.geometric(0.45)) - 1)
        else:
            nl = int(r.choice([1, 2, 3, 4, 5, 6], p=[.40, .30, .16, .08, .04, .02]))
        picks = np.minimum(np.searchsorted(cum, r.random(nl)), self.n_sku - 1)
        seen = []
        for p in picks.tolist():
            if p not in seen:
                seen.append(p)
        pct_arr = arr["pct"]["marketplace" if channel == "marketplace" else "shop"]
        pid_arr = arr["pid"]["marketplace" if channel == "marketplace" else "shop"]
        items = []
        gross_total = 0
        for ln, si in enumerate(seen, 1):
            g = self.gross_for(si, dord, channel)
            list_net = net_from_gross(g)
            if ctype == "B2B":
                qty = int(r.choice([5, 10, 12, 20, 25, 30, 50, 60], p=[.2, .2, .1, .15, .1, .1, .1, .05]))
            else:
                probs = [.7, .2, .1] if list_net < 3500 else [.85, .12, .03]
                qty = int(r.choice([1, 2, 3], p=probs))
            pct = float(pct_arr[si])
            promo_id = self.prod_promos[int(pid_arr[si])]["promo_id"] if pid_arr[si] >= 0 else ""
            if ctype == "B2B" and channel == "shop":
                tier = 0.12 if qty >= 50 else 0.08 if qty >= 25 else 0.05 if qty >= 10 else 0.0
                if tier > pct:
                    pct = tier
                    promo_id = "B2B-12" if qty >= 50 else "B2B-8" if qty >= 25 else "B2B-5"
            unit = int(math.floor(list_net * (1 - pct) + 0.5))
            items.append(dict(sku_idx=si, line_no=ln, qty=qty, list_net=list_net, pct=pct, promo_id=promo_id, unit_net=unit))
            gross_total += int(unit * qty * 1.23)
            if self.sku_is_bundle[si] and "BUNDLE" not in o["tags"]:
                o["tags"].append("BUNDLE")
        if channel == "shop" and ctype == "B2C" and gross_total >= 25000 and r.random() < 0.04:
            wc = arr["w_shop"] * (self.sku_cat == 3) * (~np.array(self.sku_is_bundle))
            if wc.sum() > 0:
                cc = np.cumsum(wc) / wc.sum()
                gi = int(min(np.searchsorted(cc, r.random()), self.n_sku - 1))
                if gi not in [it["sku_idx"] for it in items]:
                    g = self.gross_for(gi, dord, channel)
                    items.append(dict(sku_idx=gi, line_no=len(items) + 1, qty=1, list_net=net_from_gross(g), pct=1.0,
                                      promo_id="GRATIS", unit_net=0))
                    o["tags"].append("GIFT_LINE")
        o["items"] = items
        items_net = sum(it["unit_net"] * it["qty"] for it in items)
        disc = 0
        if channel == "shop" and ctype == "B2C" and items_net > 0:
            u = r.random()
            gross_basket = items_net * 1.23
            if first_order and not guest and u < 0.45:
                o["coupon_id"] = "CPN-WELCOME10"
                disc = int(math.floor(items_net * 0.10 + 0.5))
            elif r.random() < 0.06:
                o["coupon_id"] = "CPN-NEWS5"
                disc = int(math.floor(items_net * 0.05 + 0.5))
            elif gross_basket >= 15000 and r.random() < 0.05:
                o["coupon_id"] = "CPN-KOD20"
                disc = net_from_gross(2000)
        o["order_discount"] = disc
        gross_after = (items_net - disc) * 1.23
        if channel == "shop":
            if ctype == "B2B":
                fee_g = 0 if items_net >= 50000 else 1499
            else:
                fee_g = 0 if gross_after >= 19900 else (1299 if o["delivery_method"] == "kurier" else 1099)
        else:
            fee_g = 0 if gross_after >= 4500 else 999
        o["shipping_net"] = net_from_gross(fee_g) if fee_g else 0
        dd = placed_l.date() + (dt.timedelta(days=1) if placed_l.hour >= 14 else dt.timedelta(0))
        if o["delivery_method"] == "kurier":
            pdays = 1 if r.random() < 0.20 else 2
        else:
            pdays = 2 if r.random() < 0.85 else 3
        if channel == "marketplace":
            pdays = 2 if r.random() < 0.6 else 3
        o["promised"] = add_bdays(next_bday(dd), pdays)
        self.timeline(o)
        comm = 0
        if channel == "marketplace" and o["status"] != "anulowane":
            rates = COMM_RATE[source]
            for it in items:
                cat_i = int(self.sku_cat[it["sku_idx"]]) - 1
                comm += int(math.floor(it["unit_net"] * it["qty"] * rates[cat_i] + 0.5))
        o["commission"] = comm
        if o["paid_utc"] is not None and placed_utc.astimezone(TZ).month != o["paid_utc"].astimezone(TZ).month:
            o["tags"].append("MONTH_BOUNDARY")
        self.orders.append(o)
        return o

    def run(self):
        r = self.rng
        self.seed_pool()
        for di, d in enumerate(self.days):
            n = int(self.counts[di])
            if n == 0:
                continue
            arr = self.day_arrays(di)
            hrs = r.choice(24, p=HOUR_W, size=n)
            mins = r.integers(0, 60, size=n)
            secs = r.integers(0, 60, size=n)
            times = sorted(local_to_utc(d, int(h), int(m), int(s)) for h, m, s in zip(hrs, mins, secs))
            for t in times:
                self.make_order(d, di, t, arr)
        self.make_exchanges()
        self.make_controls()

    def make_exchanges(self):
        r = self.rng
        cands = [o for o in self.orders if o["status"] == "doręczone" and o["ctype"] == "B2C" and o["order_type"] == "sale"
                 and not any(i["promo_id"] == "GRATIS" for i in o["items"])]
        n_ex = int(round(0.004 * self.P["orders"]))
        if not cands:
            return
        order_idx = r.choice(len(cands), size=min(n_ex, len(cands)), replace=False)
        for oi in sorted(order_idx.tolist()):
            src = cands[oi]
            placed = src["placed_utc"] + dt.timedelta(days=int(r.integers(20, 120)), seconds=int(r.integers(0, 40000)))
            if placed > self.as_of - dt.timedelta(days=4):
                continue
            real = [it for it in src["items"] if it["unit_net"] > 0]
            it0 = real[int(r.integers(0, len(real)))]
            self.seq += 1
            pl = placed.astimezone(TZ)
            o = dict(seq=self.seq, source=src["source"], channel=src["channel"], ctype="B2C", order_type="exchange",
                     placed_utc=placed, tags=["EXCHANGE"], coupon_id="", exchange_for=(src, it0),
                     customer=src["customer"], is_guest=src["is_guest"], buyer_login=src["buyer_login"], email=src["email"],
                     rec_name=src["rec_name"], phone=src["phone"], addr=src["addr"], payment_method="brak_platnosci",
                     delivery_method=src["delivery_method"], order_discount=0, shipping_net=0, commission=0)
            g = self.gross_for(it0["sku_idx"], placed.astimezone(TZ).date().toordinal(), src["channel"])
            o["items"] = [dict(sku_idx=it0["sku_idx"], line_no=1, qty=1, list_net=net_from_gross(g), pct=1.0,
                               promo_id="EXCHANGE", unit_net=0)]
            d0 = pl.date() + (dt.timedelta(days=1) if pl.hour >= 14 else dt.timedelta(0))
            ship = next_bday(d0)
            deliver = add_bdays(ship, 2)
            o["promised"] = deliver
            o["paid_utc"] = None
            o["status"] = "doręczone" if deliver <= self.end else ("wysłane" if ship <= self.end else "złożone")
            o["ship_date"], o["deliver_date"] = ship, deliver
            self.orders.append(o)

    def make_controls(self):
        """Zamówienia kontrolne z przykładów z wymagań (stałe kwoty do testów KPI)."""
        r = self.rng
        pr = self.cat["products"]
        missing = {x["sku_id"] for x in self.cat["skus"] if x["edge_case"] == "MISSING_COST"}
        ok = [i for i, s in enumerate(self.cat["skus"]) if not s["is_bundle"]
              and pr[s["product_id"] - 1]["discontinued_date"] is None
              and pr[s["product_id"] - 1]["launch_date"] <= self.start + dt.timedelta(days=5)
              and s["sku_id"] not in missing]
        if len(ok) < 6:
            return
        pick = [ok[int(i)] for i in r.choice(len(ok), size=6, replace=False)]

        def mk(tag, day, h, mi, items, disc, paid_delta_min, number):
            self.seq += 1
            placed = local_to_utc(day, h, mi, 0)
            g = self.person()
            its = []
            for ln, (si, qty, net) in enumerate(items, 1):
                its.append(dict(sku_idx=si, line_no=ln, qty=qty, list_net=net, pct=0.0, promo_id="", unit_net=net))
            o = dict(seq=self.seq, source="shop", channel="shop", ctype="B2C", order_type="sale", placed_utc=placed,
                     tags=[tag], items=its, coupon_id="", exchange_for=None, customer=None, is_guest=True, buyer_login="",
                     email=g["email"], rec_name=f"{g['first']} {g['last']}", phone=g["phone"],
                     addr=dict(street=g["street"], city=g["city"], postal=g["postal"], voi=g["voi"]),
                     payment_method="przelew_online", delivery_method="kurier", order_discount=disc, shipping_net=1056,
                     commission=0, forced_no=number)
            paid = placed + dt.timedelta(minutes=paid_delta_min)
            o["paid_utc"] = paid
            ds = next_bday(paid.astimezone(TZ).date() + (dt.timedelta(days=1) if paid.astimezone(TZ).hour >= 14 else dt.timedelta(0)))
            o["promised"] = add_bdays(ds, 2)
            o["ship_date"], o["deliver_date"] = ds, add_bdays(ds, 2)
            o["status"] = "doręczone" if o["deliver_date"] <= self.end else "wysłane"
            if placed.astimezone(TZ).month != paid.astimezone(TZ).month:
                o["tags"].append("MONTH_BOUNDARY")
            self.orders.append(o)

        base = self.start + dt.timedelta(days=45)
        mk("CTRL_FR01_DISCOUNT", base, 10, 0, [(pick[0], 1, 8000), (pick[1], 1, 2000)], 1000, 3, "CTL-0001")
        mk("CTRL_NFR09_TIE", base + dt.timedelta(days=1), 11, 0, [(pick[2], 1, 3000), (pick[3], 1, 3000), (pick[4], 1, 3000)], 1000, 3, "CTL-0002")
        mk("CTRL_MODELBI", base + dt.timedelta(days=2), 12, 0, [(pick[0], 2, 5000), (pick[5], 1, 10000)], 2000, 3, "CTL-0003")
        d = self.start + dt.timedelta(days=30)
        while (d + dt.timedelta(days=1)).month == d.month:
            d += dt.timedelta(days=1)
        if d <= self.end - dt.timedelta(days=30):
            g1 = self.gross_for(pick[1], d.toordinal(), "shop")
            g2 = self.gross_for(pick[2], d.toordinal(), "shop")
            mk("CTRL_FR02_MONTH_BOUNDARY", d, 23, 40, [(pick[1], 1, net_from_gross(g1)), (pick[2], 1, net_from_gross(g2))], 0, 30, "CTL-0004")


# ----------------------------------------------------------------------------
# Zapis
# ----------------------------------------------------------------------------
def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Generator danych sprzedaży GadgetBox (GB-10)")
    ap.add_argument("--preset", choices=list(PRESETS), default="full")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--start", help="pierwszy dzień okresu, RRRR-MM-DD")
    ap.add_argument("--end", help="ostatni dzień okresu, RRRR-MM-DD")
    ap.add_argument("--orders", type=int, help="liczba zamówień sprzedaży (bez wymian i kontrolnych)")
    ap.add_argument("--products", type=int, help="liczba produktów (w tym ok. 3%% zestawów)")
    ap.add_argument("--brands", type=int, help="liczba marek (maks. 30)")
    ap.add_argument("--out", default="out")
    return ap.parse_args(argv)


def resolve_params(a):
    P = dict(PRESETS[a.preset])
    for k in ("seed", "start", "end", "orders", "products", "brands"):
        v = getattr(a, k)
        if v is not None:
            P[k] = v
    P["start"] = dt.date.fromisoformat(P["start"])
    P["end"] = dt.date.fromisoformat(P["end"])
    if P["brands"] > len(BRAND_NAMES) or P["brands"] < 8:
        sys.exit("--brands musi być w zakresie 8..30")
    if P["products"] < 100:
        sys.exit("--products musi być >= 100")
    return P


def main(argv=None):
    a = parse_args(argv)
    P = resolve_params(a)
    os.makedirs(a.out, exist_ok=True)
    ss = np.random.SeedSequence(P["seed"]).spawn(4)
    r_cat, r_cal, r_ord, r_exp = (np.random.default_rng(s) for s in ss)

    cat = build_catalog(r_cat, P)
    promos = build_promotions(r_cal, P, P["brands"])
    days = [P["start"] + dt.timedelta(days=i) for i in range((P["end"] - P["start"]).days + 1)]
    p_day = day_weights(r_cal, days)
    counts = r_cal.multinomial(P["orders"], p_day)

    g = OrderGen(r_ord, P, cat, promos, days, counts)
    g.run()

    orders = sorted(g.orders, key=lambda o: (o["placed_utc"], o["seq"]))
    counters = {"shop": 100000, "allegro": 0, "amazon": 0}
    item_id = 0
    for o in orders:
        src = o["source"]
        if o.get("forced_no"):
            no = o["forced_no"]
        elif src == "shop":
            counters["shop"] += 1
            no = str(counters["shop"])
        elif src == "allegro":
            no = str(uuid.UUID(int=int.from_bytes(r_ord.bytes(16), "big"), version=4))
        else:
            no = f"{int(r_ord.integers(100, 999))}-{int(r_ord.integers(0, 10 ** 7)):07d}-{int(r_ord.integers(0, 10 ** 7)):07d}"
        o["source_no"] = no
        o["order_id"] = f"{src}-{no}"
        for it in o["items"]:
            item_id += 1
            it["item_id"] = item_id

    out_root = a.out
    out = os.path.join(out_root, "model_wewnetrzny")
    os.makedirs(out, exist_ok=True)
    pr, sk = cat["products"], cat["skus"]
    write_csv(f"{out}/categories.csv", ["category_id", "category_code", "category_name"], CATEGORIES)
    write_csv(f"{out}/subcategories.csv", ["subcategory_id", "category_id", "subcategory_name"], cat["subcats"])
    write_csv(f"{out}/brands.csv", ["brand_id", "brand_code", "brand_name"],
              [(i + 1, cat["brand_codes"][i], n) for i, n in enumerate(cat["brand_names"])])
    write_csv(f"{out}/products.csv",
              ["product_id", "product_name", "category_id", "subcategory_id", "brand_id", "is_bundle", "is_seasonal",
               "launch_date", "discontinued_date", "status"],
              [(p["product_id"], p["name"], p["category_id"], p["subcategory_id"], p["brand_id"],
                str(p["is_bundle"]).lower(), str(p["is_seasonal"]).lower(), p["launch_date"].isoformat(),
                p["discontinued_date"].isoformat() if p["discontinued_date"] else "",
                "wycofany" if p["discontinued_date"] else "aktywny") for p in pr])
    write_csv(f"{out}/skus.csv",
              ["sku_id", "sku_code", "product_id", "variant_name", "ean", "ean_previous", "is_bundle",
               "shop_product_code", "listed_on_marketplace", "marketplace_offer_id", "edge_case"],
              [(s["sku_id"], s["sku_code"], s["product_id"], s["variant_name"], s["ean"], s["ean_previous"],
                str(s["is_bundle"]).lower(), s["shop_code"], str(s["listed"]).lower(), s["offer_id"], s["edge_case"])
               for s in sk])
    write_csv(f"{out}/bundle_components.csv", ["bundle_sku_id", "component_sku_id", "quantity"], cat["bundle_components"])
    write_csv(f"{out}/sku_price_history.csv",
              ["sku_id", "valid_from", "valid_to", "list_price_gross", "list_price_net"],
              [(s, f.isoformat(), t.isoformat() if t else "", money(gr), money(nt)) for s, f, t, gr, nt in cat["price_rows"]])
    write_csv(f"{out}/erp_cost_history.csv",
              ["sku_id", "valid_from", "valid_to", "unit_cost_net", "cost_method"],
              [(s, f.isoformat(), t.isoformat() if t else "", money(c), "SREDNIA_WAZONA") for s, f, t, c in cat["cost_rows"]])
    write_csv(f"{out}/promotions.csv",
              ["promo_id", "promo_name", "promo_type", "channel_scope", "scope_type", "scope_ref", "discount_pct",
               "discount_fixed_net", "valid_from", "valid_to", "min_qty"],
              [(p["promo_id"], p["name"], p["promo_type"], p["channel_scope"], p["scope_type"], p["scope_ref"],
                f"{p['pct'] * 100:.2f}", money(p["fixed_g"]), p["valid_from"].isoformat(), p["valid_to"].isoformat(),
                p["min_qty"]) for p in promos])
    write_csv(f"{out}/customers.csv",
              ["customer_id", "customer_type", "registered_at", "first_name", "last_name", "company_name", "nip", "email",
               "phone", "street", "city", "postal_code", "voivodeship", "country", "marketing_consent", "created_before_period"],
              [(c["customer_id"], c["ctype"], iso_local(c["registered_utc"]), c["first"], c["last"], c["company"], c["nip"],
                c["email"], c["phone"], c["street"], c["city"], c["postal"], c["voi"], "PL", str(c["consent"]).lower(),
                str(c["prehistory"]).lower()) for c in g.customers])
    order_rows, item_rows = [], []
    for o in orders:
        ex_o = ex_i = ""
        if o["exchange_for"]:
            ex_o, ex_i = o["exchange_for"][0]["order_id"], o["exchange_for"][1]["item_id"]
        a_ = o["addr"]
        order_rows.append((
            o["order_id"], o["source"], o["source_no"], o["channel"], o["order_type"], o["status"],
            iso_local(o["placed_utc"]), iso_local(o["paid_utc"]) if o["paid_utc"] else "", o["payment_method"],
            g.customers[o["customer"]]["customer_id"] if o["customer"] is not None else "", o["ctype"],
            str(o["is_guest"]).lower(), o["buyer_login"], o["email"], o["rec_name"], o["phone"], a_["street"], a_["city"],
            a_["postal"], a_["voi"], "PL", o["delivery_method"], o["promised"].isoformat(), o["coupon_id"],
            money(o["order_discount"]), money(o["shipping_net"]), money(o["commission"]), "PLN", ex_o, ex_i,
            "|".join(o["tags"])))
        for it in o["items"]:
            s = sk[it["sku_idx"]]
            item_rows.append((it["item_id"], o["order_id"], it["line_no"], s["sku_id"], s["product_id"], it["qty"],
                              money(it["list_net"]), f"{it['pct'] * 100:.2f}", it["promo_id"], money(it["unit_net"]),
                              money(it["unit_net"] * it["qty"]), VAT_PCT))
    write_csv(f"{out}/orders.csv",
              ["order_id", "source_system", "source_order_no", "channel", "order_type", "order_status", "placed_at", "paid_at",
               "payment_method", "customer_id", "customer_type", "is_guest", "buyer_login", "buyer_email", "recipient_name",
               "recipient_phone", "ship_street", "ship_city", "ship_postal_code", "ship_voivodeship", "ship_country",
               "delivery_method", "promised_delivery_date", "coupon_id", "order_discount_net", "shipping_fee_net",
               "marketplace_commission_net", "currency", "exchange_for_order_id", "exchange_for_item_id", "edge_cases"],
              order_rows)
    write_csv(f"{out}/order_items.csv",
              ["order_item_id", "order_id", "line_no", "sku_id", "product_id", "quantity", "list_unit_price_net",
               "product_discount_pct", "promo_id", "unit_price_net", "line_net", "vat_rate"], item_rows)

    files = sorted(f for f in os.listdir(out) if f.endswith(".csv"))
    manifest = dict(generator="generate_sales.py", generator_version=GENERATOR_VERSION, numpy_version=np.__version__,
                    python_version=".".join(map(str, sys.version_info[:3])),
                    parameters=dict(seed=P["seed"], start=P["start"].isoformat(), end=P["end"].isoformat(),
                                    orders=P["orders"], products=P["products"], brands=P["brands"], preset=a.preset),
                    row_counts={f: sum(1 for _ in open(f"{out}/{f}", encoding="utf-8")) - 1 for f in files},
                    sha256={f: sha256(f"{out}/{f}") for f in files})
    with open(f"{out}/manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import export_contract
    st = export_contract.export(sys.modules[__name__], P, cat, promos, g, orders, r_exp, out_root, P["seed"])
    print(f"OK: {len(orders)} zamówień, {len(item_rows)} pozycji, {len(g.customers)} klientów, {len(sk)} SKU -> {out_root}")
    print(f"    dostawy: {', '.join(st['delivery_days'])}; przykłady z kontraktu: {'tak' if st['demo'] else 'nie (okres ich nie obejmuje)'}")


if __name__ == "__main__":
    main()
