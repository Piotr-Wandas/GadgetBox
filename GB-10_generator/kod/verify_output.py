#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Weryfikacja wyników generatora sprzedaży (GB-10): kryteria odbioru, spójność kluczy i danych,
raport liczności (raport_licznosci.md / .json) oraz próbka identyfikatorów dla GB-11, GB-12, GB-14.

Użycie:  python verify_output.py out/full
Kod wyjścia 0 = wszystkie kontrole integralności i (dla presetu full) wszystkie kryteria spełnione.
"""
import bisect
import csv
import datetime as dt
import json
import os
import sys
from collections import Counter, defaultdict


def nf(x, dec=0):
    """Liczba z odstępem jako separatorem tysięcy (bez ruszania reszty tekstu)."""
    return f"{x:,.{dec}f}".replace(",", " ")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_sales import charm, net_from_gross, EDGE_TAGS_REQUIRED  # noqa: E402


def rd(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def g(s):  # "123.45" -> 12345
    return int(s.replace(".", "")) if s else 0


def ean_ok(e):
    if len(e) != 13 or not e.isdigit():
        return False
    s = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(e[:12]))
    return (10 - s % 10) % 10 == int(e[12])


def main(d):
    man = json.load(open(f"{d}/manifest.json", encoding="utf-8"))
    P = man["parameters"]
    full = P["preset"] == "full"
    T = {n: rd(f"{d}/{n}.csv") for n in
         ["categories", "subcategories", "brands", "products", "skus", "bundle_components", "sku_price_history",
          "erp_cost_history", "promotions", "customers", "orders", "order_items"]}
    orders, items, skus, prods = T["orders"], T["order_items"], T["skus"], T["products"]
    checks = []

    def chk(grp, desc, ok, detail=""):
        checks.append((grp, desc, bool(ok), str(detail)))

    def uniq(rows, col):
        c = Counter(r[col] for r in rows)
        return sum(1 for v in c.values() if v > 1)
    for tbl, col in [("orders", "order_id"), ("order_items", "order_item_id"), ("skus", "sku_id"), ("skus", "sku_code"),
                     ("products", "product_id"), ("customers", "customer_id"), ("brands", "brand_id")]:
        chk("Integralność", f"Unikalność {tbl}.{col}", uniq(T[tbl], col) == 0, f"duplikaty: {uniq(T[tbl], col)}")
    eans = [s["ean"] for s in skus if s["ean"]]
    chk("Integralność", "Unikalność i poprawność cyfry kontrolnej EAN",
        len(eans) == len(set(eans)) and all(ean_ok(e) for e in eans), f"EAN: {len(eans)}")
    chk("Integralność", "Zestawy nie mają EAN, pozostałe SKU mają",
        all((s["is_bundle"] == "true") == (s["ean"] == "") for s in skus))

    oid = {o["order_id"]: o for o in orders}
    sid = {s["sku_id"]: s for s in skus}
    pid = {p["product_id"]: p for p in prods}
    cid = {c["customer_id"]: c for c in T["customers"]}
    catid = {c["category_id"] for c in T["categories"]}
    subid = {s["subcategory_id"]: s for s in T["subcategories"]}
    brid = {b["brand_id"] for b in T["brands"]}
    item_id_set = {i["order_item_id"] for i in items}

    bad = sum(1 for i in items if i["order_id"] not in oid)
    chk("Integralność", "Każda pozycja wskazuje istniejące zamówienie", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for i in items if i["sku_id"] not in sid or sid[i["sku_id"]]["product_id"] != i["product_id"] or i["product_id"] not in pid)
    chk("Integralność", "Każda pozycja wskazuje istniejący SKU i produkt (zgodne ze słownikiem SKU)", bad == 0, f"naruszeń: {bad}")
    n_items = Counter(i["order_id"] for i in items)
    chk("Integralność", "Każde zamówienie ma co najmniej 1 pozycję", all(o["order_id"] in n_items for o in orders),
        f"bez pozycji: {sum(1 for o in orders if o['order_id'] not in n_items)}")
    dup = sum(1 for k, v in Counter((i["order_id"], i["sku_id"]) for i in items).items() if v > 1)
    chk("Integralność", "Brak zdublowanego SKU w jednym zamówieniu", dup == 0, f"duplikatów: {dup}")
    bad = sum(1 for s in skus if s["product_id"] not in pid)
    bad += sum(1 for p in prods if p["category_id"] not in catid or p["brand_id"] not in brid
               or p["subcategory_id"] not in subid or subid[p["subcategory_id"]]["category_id"] != p["category_id"])
    chk("Integralność", "Hierarchia kategoria → podkategoria → produkt → SKU i marki spójne", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["customer_id"] and o["customer_id"] not in cid)
    chk("Integralność", "customer_id w zamówieniach istnieje w customers", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for b in T["bundle_components"] if b["bundle_sku_id"] not in sid or b["component_sku_id"] not in sid)
    chk("Integralność", "Składniki zestawów istnieją w SKU", bad == 0)
    ex = [o for o in orders if o["order_type"] == "exchange"]
    bad = sum(1 for o in ex if o["exchange_for_order_id"] not in oid or o["exchange_for_item_id"] not in item_id_set)
    chk("Integralność", "Zamówienia wymiany wskazują istniejące zamówienie i pozycję", bad == 0, f"wymian: {len(ex)}")

    sales = [o for o in orders if o["order_type"] == "sale"]
    start, end = P["start"], P["end"]
    bad = sum(1 for o in orders if not (start <= o["placed_at"][:10] <= end))
    chk("Spójność", "Daty zamówień w zadanym okresie", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["paid_at"] and dt.datetime.fromisoformat(o["paid_at"]) < dt.datetime.fromisoformat(o["placed_at"]))
    chk("Spójność", "Płatność nie wcześniej niż złożenie zamówienia", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["promised_delivery_date"] < o["placed_at"][:10])
    chk("Spójność", "Obiecany termin dostawy nie wcześniej niż złożenie", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["customer_id"] and
              dt.datetime.fromisoformat(cid[o["customer_id"]]["registered_at"]) > dt.datetime.fromisoformat(o["placed_at"]))
    chk("Spójność", "Klient zarejestrowany nie później niż jego zamówienie", bad == 0, f"naruszeń: {bad}")
    bad = 0
    for o in ex:
        orig = oid.get(o["exchange_for_order_id"])
        if orig and dt.datetime.fromisoformat(orig["placed_at"]) >= dt.datetime.fromisoformat(o["placed_at"]):
            bad += 1
    chk("Spójność", "Wymiana po zamówieniu pierwotnym", bad == 0)
    bad = sum(1 for o in orders if o["order_status"] == "złożone" and o["paid_at"])
    bad += sum(1 for o in orders if o["order_status"] == "opłacone" and not o["paid_at"])
    chk("Spójność", "Statusy „złożone” bez płatności i „opłacone” z płatnością", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["order_status"] in ("wysłane", "doręczone") and not o["paid_at"]
              and o["order_type"] == "sale" and o["payment_method"] not in ("pobranie", "przelew_odroczony"))
    chk("Spójność", "Wysłane/doręczone bez płatności tylko dla pobrania i odroczonego przelewu B2B", bad == 0, f"naruszeń: {bad}")
    ex_ids = {o["order_id"] for o in ex}
    bad = sum(1 for i in items if i["order_id"] in ex_ids and g(i["unit_price_net"]) != 0) + sum(1 for o in ex if o["paid_at"])
    chk("Spójność", "Wymiany: cena 0 zł i brak płatności", bad == 0)

    bad_act = bad_mkt = 0
    for i in items:
        o = oid[i["order_id"]]
        if o["order_type"] != "sale":
            continue
        p = pid[i["product_id"]]
        day = o["placed_at"][:10]
        if day < p["launch_date"] or (p["discontinued_date"] and day >= p["discontinued_date"]):
            bad_act += 1
        if o["channel"] == "marketplace" and sid[i["sku_id"]]["listed_on_marketplace"] != "true":
            bad_mkt += 1
    chk("Spójność", "Sprzedaż tylko w okresie aktywności produktu (premiera–wycofanie)", bad_act == 0, f"naruszeń: {bad_act}")
    chk("Spójność", "Marketplace sprzedaje tylko SKU z ofertą", bad_mkt == 0, f"naruszeń: {bad_mkt}")

    ph = defaultdict(lambda: ([], []))
    for r in sorted(T["sku_price_history"], key=lambda r: (int(r["sku_id"]), r["valid_from"])):
        ph[r["sku_id"]][0].append(r["valid_from"])
        ph[r["sku_id"]][1].append(g(r["list_price_gross"]))
    comps = defaultdict(list)
    for b in T["bundle_components"]:
        comps[b["bundle_sku_id"]].append((b["component_sku_id"], int(b["quantity"])))

    def gross_shop(sku, day):
        if sku in comps:
            return charm(sum(q * gross_shop(c, day) / 100.0 for c, q in comps[sku]) * 0.90)
        ds, vs = ph[sku]
        k = bisect.bisect_right(ds, day) - 1
        return vs[max(k, 0)]

    def gross_ch(sku, day, ch):
        if ch == "shop":
            return gross_shop(sku, day)
        if sku in comps:
            return charm(sum(q * gross_ch(c, day, ch) / 100.0 for c, q in comps[sku]) * 0.90)
        return charm(gross_shop(sku, day) / 100.0 * 1.03)
    bad_price = bad_ctrl = 0
    for i in items:
        o = oid[i["order_id"]]
        if "CTRL_" in o["edge_cases"] and "FR02" not in o["edge_cases"]:
            bad_ctrl += 1
            continue
        exp = net_from_gross(gross_ch(i["sku_id"], o["placed_at"][:10], o["channel"]))
        if g(i["list_unit_price_net"]) != exp:
            bad_price += 1
    chk("Spójność", "Cena katalogowa pozycji zgodna z historią cen na dzień zamówienia", bad_price == 0,
        f"naruszeń: {bad_price} (pominięto {bad_ctrl} pozycji kontrolnych z narzuconą ceną)")
    bad = 0
    for i in items:
        lst, pct, unit, qty = g(i["list_unit_price_net"]), float(i["product_discount_pct"]) / 100, g(i["unit_price_net"]), int(i["quantity"])
        if abs(unit - int(lst * (1 - pct) + 0.5)) > 1 or g(i["line_net"]) != unit * qty:
            bad += 1
    chk("Spójność", "Cena po rabacie i wartość pozycji = ilość × cena (tolerancja 1 gr na zaokrąglenie)", bad == 0, f"naruszeń: {bad}")
    sums = Counter()
    for i in items:
        sums[i["order_id"]] += g(i["line_net"])
    bad = sum(1 for o in orders if g(o["order_discount_net"]) > sums[o["order_id"]] * 0.5 + 1)
    chk("Spójność", "Rabat zamówienia nie przekracza 50% wartości pozycji", bad == 0, f"naruszeń: {bad}")
    bad = sum(1 for o in orders if o["channel"] == "shop" and g(o["marketplace_commission_net"]) != 0) \
        + sum(1 for o in orders if o["order_status"] == "anulowane" and g(o["marketplace_commission_net"]) != 0)
    chk("Spójność", "Prowizja marketplace tylko dla niezanulowanych zamówień marketplace", bad == 0)
    ctrl = {o["source_order_no"]: o for o in orders if o["source_order_no"].startswith("CTL-")}
    ok_ctrl = True
    if full:
        ctrl_ids = {o["order_id"]: no for no, o in ctrl.items()}
        ctrl_items = defaultdict(list)
        for i in items:
            if i["order_id"] in ctrl_ids:
                ctrl_items[ctrl_ids[i["order_id"]]].append((g(i["unit_price_net"]), int(i["quantity"])))

        def its(no):
            return ctrl_items[no]
        ok_ctrl = (len(ctrl) == 4 and sorted(its("CTL-0001")) == [(2000, 1), (8000, 1)] and g(ctrl["CTL-0001"]["order_discount_net"]) == 1000
                   and sorted(its("CTL-0002")) == [(3000, 1)] * 3 and g(ctrl["CTL-0002"]["order_discount_net"]) == 1000
                   and sorted(its("CTL-0003")) == [(5000, 2), (10000, 1)] and g(ctrl["CTL-0003"]["order_discount_net"]) == 2000
                   and ctrl["CTL-0004"]["placed_at"][5:7] != ctrl["CTL-0004"]["paid_at"][5:7])
    chk("Spójność", "Zamówienia kontrolne CTL-0001..0004 zgodne z przykładami z wymagań (FR-01, NFR-09, Model BI, FR-02)", ok_ctrl)

    paid_sales = [o for o in sales if o["paid_at"]]
    months = sorted({o["placed_at"][:7] for o in orders})
    span = (dt.date.fromisoformat(max(o["placed_at"][:10] for o in orders)) - dt.date.fromisoformat(min(o["placed_at"][:10] for o in orders))).days + 1
    crit = []

    def cr(desc, ok, detail):
        crit.append((desc, bool(ok), detail))
    cr("Okres ≥ 24 miesięcy", len(months) >= 24 and span >= 730, f"{len(months)} miesięcy kalendarzowych, {span} dni")
    cr("Zamówienia sprzedaży ≥ 100 000", len(sales) >= 100000 and len(paid_sales) >= 100000,
       f"zamówień sprzedaży: {nf(len(sales))}, w tym opłaconych: {nf(len(paid_sales))}")
    sale_ids = {o["order_id"] for o in sales}
    n_lines = sum(1 for i in items if i["order_id"] in sale_ids)
    cr("Pozycje zamówień ≈ 240 000 (kontrakt GB-09, tolerancja ±10%)", 216000 <= n_lines <= 264000,
       f"pozycji zamówień sprzedaży: {nf(n_lines)}, średnio {n_lines / max(len(sales), 1):.2f} na zamówienie")
    cr("Produkty ≥ 2 000", len(prods) >= 2000, f"{len(prods)} produktów, {len(skus)} SKU")
    cr("Kategorie ≥ 8", len(T["categories"]) >= 8, f"{len(T['categories'])} kategorii, {len(T['subcategories'])} podkategorii")
    cr("Marki ≥ 30", len({p['brand_id'] for p in prods}) >= 30, f"{len({p['brand_id'] for p in prods})} marek w produktach")
    ct = Counter(o["customer_type"] for o in sales)
    cr("Klienci B2B i B2C", ct["B2B"] > 0 and ct["B2C"] > 0, f"B2C: {ct['B2C']}, B2B: {ct['B2B']}")
    ch = Counter(o["channel"] for o in sales)
    cr("Sklep i marketplace", ch["shop"] > 0 and ch["marketplace"] > 0, f"sklep: {ch['shop']}, marketplace: {ch['marketplace']}")
    guests = sum(1 for o in sales if o["is_guest"] == "true")
    cr("Klienci-goście", guests > 0, f"zamówień gości: {guests}")
    promo_items = sum(1 for i in items if i["promo_id"] and not i["promo_id"].startswith(("B2B", "GRATIS", "EXCHANGE")))
    coupons = sum(1 for o in orders if o["coupon_id"])
    cr("Promocje", promo_items > 0 and coupons > 0, f"pozycji z promocją produktową: {promo_items}, zamówień z kuponem: {coupons}")
    by_month = Counter(o["placed_at"][5:7] for o in paid_sales)
    avg = sum(by_month.values()) / 12
    idx = {m: by_month[m] / avg for m in sorted(by_month)}
    cr("Sezonowość (listopad/grudzień ≥ 1,3× średniej miesięcznej)", max(idx.get("11", 0), idx.get("12", 0)) >= 1.3,
       f"indeks listopad {idx.get('11', 0):.2f}, grudzień {idx.get('12', 0):.2f}")
    tags = Counter()
    for o in orders:
        for t in o["edge_cases"].split("|"):
            if t:
                tags[t] += 1
    sku_tags = Counter(s["edge_case"] for s in skus if s["edge_case"])
    missing = [t for t in EDGE_TAGS_REQUIRED if tags[t] == 0]
    cr("Przypadki brzegowe (wszystkie typy występują)", not missing, "brak: " + ", ".join(missing) if missing else f"{len(EDGE_TAGS_REQUIRED)} typów, "
       f"SKU: {dict(sku_tags)}")

    paid_net = Counter()
    paid_cnt = Counter()
    order_net = {}
    for o in paid_sales:
        n = sums[o["order_id"]] - g(o["order_discount_net"])
        order_net[o["order_id"]] = n
        paid_net[o["placed_at"][:7]] += n
        paid_cnt[o["placed_at"][:7]] += 1
    tot_net = sum(order_net.values())
    lines = []
    A = lines.append
    A("# Raport liczności – GB-10 (generator sprzedaży)\n")
    A(f"- Wersja generatora: {man['generator_version']} (Python {man['python_version']}, numpy {man['numpy_version']})")
    A(f"- Parametry: seed={P['seed']}, okres {P['start']} – {P['end']}, zamówienia={P['orders']}, produkty={P['products']}, marki={P['brands']}, preset={P['preset']}")
    A("- Polecenie: `python generate_sales.py --preset " + P["preset"] + " --out <katalog>`\n")
    A("## Kryteria odbioru\n")
    A("| Kryterium | Wynik | Wartość |\n|---|---|---|")
    for desc, ok, det in crit:
        A(f"| {desc} | {'✔' if ok else '✘'} | {det} |")
    A("\n## Liczności plików\n")
    A("| Plik | Wierszy |\n|---|---|")
    for f_, n in man["row_counts"].items():
        A(f"| {f_} | {nf(n)} |")
    A("\n## Kontrole integralności i spójności\n")
    A("| Grupa | Kontrola | Wynik | Szczegóły |\n|---|---|---|---|")
    for grp, desc, ok, det in checks:
        A(f"| {grp} | {desc} | {'✔' if ok else '✘'} | {det} |")
    A("\n## Struktura sprzedaży\n")
    A(f"- Sprzedaż netto opłaconych zamówień (po rabacie zamówienia, bez dostawy): {nf(tot_net / 100, 2)} zł; AOV: {nf(tot_net / max(1, len(paid_sales)) / 100, 2)} zł")
    for lab, key in (("Kanał", "channel"), ("System źródłowy", "source_system"), ("Typ klienta", "customer_type"), ("Status", "order_status"), ("Płatność", "payment_method")):
        c = Counter(o[key] for o in sales)
        A(f"- {lab}: " + ", ".join(f"{k}: {v} ({v / len(sales):.1%})" for k, v in c.most_common()))
    shop_sales = [o for o in sales if o["channel"] == "shop"]
    A(f"- Goście w sklepie: {sum(1 for o in shop_sales if o['is_guest'] == 'true') / len(shop_sales):.1%} zamówień sklepu")
    A(f"- Pozycji z rabatem produktowym lub ilościowym: {sum(1 for i in items if g(i['unit_price_net']) < g(i['list_unit_price_net']) and i['promo_id'] not in ('GRATIS', 'EXCHANGE')) / len(items):.1%}; zamówień z kuponem: {coupons / len(orders):.1%}")
    reg = Counter(o["customer_id"] for o in sales if o["customer_id"])
    A(f"- Klienci zarejestrowani z zamówieniem: {nf(len(reg))}, z min. 2 zamówieniami: {sum(1 for v in reg.values() if v >= 2) / max(1, len(reg)):.1%}")
    A(f"- Zamówienia gości/marketplace bez customer_id: {nf(sum(1 for o in sales if not o['customer_id']))}")
    shop_emails = {c["email"] for c in T["customers"]}
    A(f"- Kupujący marketplace z e-mailem klienta sklepu (identyfikacja między kanałami): {sum(1 for o in sales if o['channel'] == 'marketplace' and o['buyer_email'] in shop_emails)}")
    A("\n## Zamówienia opłacone wg miesiąca\n")
    A("| Miesiąc | Zamówień | Sprzedaż netto (zł) |\n|---|---|---|")
    for m in sorted(paid_cnt):
        A(f"| {m} | {nf(paid_cnt[m])} | {nf(paid_net[m] / 100, 2)} |")
    A("\n## Katalog\n")
    catname = {c["category_id"]: c["category_name"] for c in T["categories"]}
    pc = Counter(p["category_id"] for p in prods)
    skc = Counter(pid[s["product_id"]]["category_id"] for s in skus)
    cat_net = Counter()
    for i in items:
        if i["order_id"] in order_net:
            cat_net[pid[i["product_id"]]["category_id"]] += g(i["line_net"])
    A("| Kategoria | Produktów | SKU | Udział w sprzedaży |\n|---|---|---|---|")
    tn = sum(cat_net.values()) or 1
    for c in sorted(catname, key=int):
        A(f"| {catname[c]} | {pc[c]} | {skc[c]} | {cat_net[c] / tn:.1%} |")
    A(f"\n- Zestawy: {sum(1 for p in prods if p['is_bundle'] == 'true')}; produkty wycofane: {sum(1 for p in prods if p['discontinued_date'])}; produkty z kosztem w ERP: {len({r['sku_id'] for r in T['erp_cost_history']})} SKU")
    A(f"- Produkty, które sprzedały się co najmniej raz: {nf(len({i['product_id'] for i in items if i['order_id'] in order_net}))} z {nf(len(prods))}")
    A("\n## Przypadki brzegowe\n")
    A("| Znacznik | Zamówień |\n|---|---|")
    for t, n in sorted(tags.items()):
        A(f"| {t} | {n} |")
    A("\nZnaczniki na SKU (kolumna `edge_case` w skus.csv): " + (", ".join(f"{k}: {v}" for k, v in sorted(sku_tags.items())) or "brak"))
    A("\n## Podsumowanie\n")
    n_bad = sum(1 for c in checks if not c[2])
    n_crit_bad = sum(1 for c in crit if not c[1])
    A(f"- Kontrole integralności i spójności: {len(checks) - n_bad}/{len(checks)} zaliczone")
    A(f"- Kryteria odbioru: {len(crit) - n_crit_bad}/{len(crit)} zaliczone" + ("" if full else " (preset sample nie musi spełniać wolumenów)"))
    with open(f"{d}/raport_licznosci.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(f"{d}/raport_licznosci.json", "w", encoding="utf-8") as f:
        json.dump(dict(parameters=P, criteria=[dict(opis=a, ok=b, wartosc=c) for a, b, c in crit],
                       checks=[dict(grupa=a, opis=b, ok=c, szczegoly=e) for a, b, c, e in checks],
                       tags=dict(tags), month_index=idx), f, ensure_ascii=False, indent=2)

    by_item = defaultdict(list)
    for i in items:
        by_item[i["order_id"]].append(i)
    chosen, seen_tag = [], defaultdict(int)
    for o in orders:
        for t in (o["edge_cases"].split("|") if o["edge_cases"] else []):
            if seen_tag[t] < 3:
                seen_tag[t] += 1
                chosen.append((o, t))
    plain = [o for o in orders if not o["edge_cases"]]
    step = max(1, len(plain) // 12)
    for o in plain[::step][:12]:
        chosen.append((o, "PLAIN"))
    with open(f"{d}/sample_ids.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case", "order_id", "order_type", "channel", "customer_type", "order_item_ids", "sku_ids", "sku_codes"])
        for o, t in chosen:
            its = by_item[o["order_id"]]
            w.writerow([t, o["order_id"], o["order_type"], o["channel"], o["customer_type"],
                        "|".join(i["order_item_id"] for i in its), "|".join(i["sku_id"] for i in its),
                        "|".join(sid[i["sku_id"]]["sku_code"] for i in its)])
    ok_all = n_bad == 0 and (n_crit_bad == 0 or not full)
    print(f"Integralność: {len(checks) - n_bad}/{len(checks)}; kryteria: {len(crit) - n_crit_bad}/{len(crit)}")
    for c in checks:
        if not c[2]:
            print("  ✘", c[0], "-", c[1], "-", c[3])
    for c in crit:
        if not c[1]:
            print("  ✘ kryterium:", c[0], "-", c[2])
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "out/full"))
