# -*- coding: utf-8 -*-
"""
GB-10 v1.1 – eksport danych do dostawy zgodnej z kontraktem źródeł (etap 5, GB-09).

Moduł dostaje model wewnętrzny generatora (katalog, klienci, zamówienia) i zapisuje:
  dostawy/<dzień danych>/{manifest.json, shop/, marketplace/, erp/}   – dostawy wg kontraktu
  testy_negatywne/                                                    – dostawy z błędami całego pliku/dostawy (T-01, T-06, T-07)
  przekazanie/                                                        – pliki dla GB-11 i GB-12

Dostawy są przyrostowe (R-08): pierwsza zawiera całą historię do pierwszego dnia danych,
kolejne tylko wiersze zmienione w ich dniu. Dzięki temu zmiana segmentu klienta
(SCD2) i historia statusów powstają tak, jak w prawdziwym ładowaniu.
Wszystkie losowe wartości pochodzą z osobnego strumienia r_exp, więc dane wewnętrzne
(model_wewnetrzny) nie zmieniają się względem v1.0.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import os
from collections import defaultdict


# --- kolumny plików wg kontraktu (kolejność jak w przykładach kontraktu) ----------------
SHOP_ORDERS = ["order_number", "order_type", "rma_case_number", "customer_ref", "guest_email", "ordered_at",
               "basket_discount_pln", "shipping_fee_pln", "order_net_pln", "delivery_name", "delivery_phone",
               "delivery_street", "delivery_city", "delivery_postal_code", "updated_at"]
MP_ORDERS = ["order_number", "order_type", "rma_case_number", "customer_ref", "ordered_at",
             "basket_discount_pln", "shipping_fee_pln", "order_net_pln", "order_commission_net_pln",
             "delivery_name", "delivery_phone", "delivery_street", "delivery_city", "delivery_postal_code",
             "updated_at"]
SHOP_LINES = ["order_number", "line_no", "offer_code", "quantity", "unit_price_net_pln", "product_discount_pln",
              "promotion_code", "original_order_number", "original_line_no", "updated_at"]
MP_LINES = SHOP_LINES[:-1] + ["commission_net_pln", "updated_at"]
PAYMENTS = ["payment_id", "order_number", "confirmed_at", "amount_gross_pln"]
STATUSES = ["order_number", "status_code", "changed_at"]
CUSTOMERS = ["customer_ref", "email", "first_name", "last_name", "phone", "street", "city", "postal_code",
             "segment", "segment_since", "updated_at"]
OFFERS = ["offer_code", "sku_code"]
PRICES = ["offer_code", "valid_from", "list_price_net_pln"]
PROMOS = ["promotion_code", "promotion_name", "valid_from", "valid_to"]
CONTROL = ["source_system", "file", "record_key", "expected_code", "description"]

SCHEMA = {
    "shop": {"orders.csv": SHOP_ORDERS, "order_lines.csv": SHOP_LINES, "payments.csv": PAYMENTS,
             "order_status_history.csv": STATUSES, "customers.csv": CUSTOMERS, "offers.csv": OFFERS,
             "prices.csv": PRICES, "promotions.csv": PROMOS},
    "marketplace": {"orders.csv": MP_ORDERS, "order_lines.csv": MP_LINES, "payments.csv": PAYMENTS,
                    "order_status_history.csv": STATUSES, "customers.csv": CUSTOMERS, "offers.csv": OFFERS,
                    "prices.csv": PRICES, "promotions.csv": PROMOS},
    "erp": {"categories.csv": ["category_code", "category_name", "is_active", "parent_category_code", "slow_moving_days"],
            "brands.csv": ["brand_code", "brand_name"],
            "products.csv": ["product_code", "product_name", "category_code", "brand_code"],
            "skus.csv": ["sku_code", "product_code", "variant_name", "is_bundle", "is_seasonal", "is_active",
                         "withdrawn_on", "updated_at"],
            "bundle_components.csv": ["bundle_sku_code", "component_sku_code", "quantity"],
            "sku_ean.csv": ["ean", "sku_code"]},
}

TERYT = {"dolnośląskie": "02", "kujawsko-pomorskie": "04", "lubelskie": "06", "lubuskie": "08", "łódzkie": "10",
         "małopolskie": "12", "mazowieckie": "14", "opolskie": "16", "podkarpackie": "18", "podlaskie": "20",
         "pomorskie": "22", "śląskie": "24", "świętokrzyskie": "26", "warmińsko-mazurskie": "28",
         "wielkopolskie": "30", "zachodniopomorskie": "32"}
ONLINE_PAY = {"blik", "karta", "przelew_online", "przelew_tradycyjny", "platnosc_marketplace"}
DELIVERY_CODE = {"kurier": "courier", "paczkomat": "parcel_locker"}


def _write(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([r.get(c, "") for c in header])


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def _count_rows(path):
    with open(path, "rb") as f:
        n = sum(1 for _ in f)
    return max(n - 1, 0)


def write_manifest(delivery_dir, day, seed, version, generator="GB-10", synthetic=True, extra=None):
    files = []
    for root, _, names in os.walk(delivery_dir):
        for n in sorted(names):
            if n == "manifest.json":
                continue
            p = os.path.join(root, n)
            files.append(dict(path=os.path.relpath(p, delivery_dir).replace(os.sep, "/"), rows=_count_rows(p), sha256=_sha(p)))
    files.sort(key=lambda x: x["path"])
    m = dict(generator=generator, generator_version=version, seed=seed, data_day=day, files=files)
    if synthetic is not None:
        m["synthetic"] = synthetic
    if extra:
        m.update(extra)
    with open(os.path.join(delivery_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def export(H, P, cat, promos, g, orders, r, out, seed):
    """H – moduł generate_sales (funkcje pomocnicze); r – strumień losowy tylko dla eksportu."""
    money, iso, TZ, l2u = H.money, H.iso_local, H.TZ, H.local_to_utc
    ONE = dt.timedelta(days=1)
    start, end = P["start"], P["end"]
    c0 = end.replace(day=1) - ONE
    cuts = [c0, end, end + ONE] if c0 >= start else [end, end + ONE]
    nW = len(cuts)

    def win(d):
        for k, c in enumerate(cuts):
            if d <= c:
                return k
        return None

    def winc(d):
        w = win(d)
        return nW - 1 if w is None else w

    def lwin(ts):
        return win(ts.astimezone(TZ).date())

    F = [defaultdict(list) for _ in range(nW)]   # F[k]["shop/orders.csv"] -> lista słowników
    CC = defaultdict(list)                       # control_cases po źródle
    GB11, GB12, EDGE, FREE = [], [], [], []

    def put(k, path, row):
        F[k][path].append(row)

    def case(src, file, key, code, desc):
        CC[src].append(dict(source_system=src, file=file, record_key=key, expected_code=code, description=desc))

    def b(x):
        return "true" if x else "false"

    # ------------------------------------------------------------------ katalog ERP
    pr, sk = cat["products"], cat["skus"]
    cat_codes = {cid: code for cid, code, _ in H.CATEGORIES}
    sub_code, cnt = {}, defaultdict(int)
    for sid, cid, _name in cat["subcats"]:
        cnt[cid] += 1
        sub_code[sid] = f"{cat_codes[cid]}-{cnt[cid]:02d}"
    for cid, code, name in H.CATEGORIES:
        put(0, "erp/categories.csv", dict(category_code=code, category_name=name, is_active="true",
                                          parent_category_code="", slow_moving_days=90))
    for sid, cid, name in cat["subcats"]:
        put(0, "erp/categories.csv", dict(category_code=sub_code[sid], category_name=name, is_active="true",
                                          parent_category_code=cat_codes[cid], slow_moving_days=90))
    for code, name in zip(cat["brand_codes"], cat["brand_names"]):
        put(0, "erp/brands.csv", dict(brand_code=code, brand_name=name))

    def pcode(pid):
        return f"PRD-{pid:05d}"

    sku_win, sku_code_of = {}, {}
    for p in pr:
        put(winc(p["launch_date"]), "erp/products.csv",
            dict(product_code=pcode(p["product_id"]), product_name=p["name"],
                 category_code=sub_code[p["subcategory_id"]], brand_code=cat["brand_codes"][p["brand_id"] - 1]))
    for s in sk:
        p = pr[s["product_id"] - 1]
        w0 = winc(p["launch_date"])
        sku_win[s["sku_id"]] = w0
        sku_code_of[s["sku_id"]] = s["sku_code"]
        base = dict(sku_code=s["sku_code"], product_code=pcode(p["product_id"]), variant_name=s["variant_name"],
                    is_bundle=b(s["is_bundle"]), is_seasonal=b(p["is_seasonal"]), is_active="true", withdrawn_on="",
                    updated_at=iso(l2u(p["launch_date"], 8, 0, 0)))
        dd = p["discontinued_date"]
        if dd:
            w1 = winc(dd)
            off = dict(base, is_active="false", withdrawn_on=dd.isoformat(), updated_at=iso(l2u(dd, 8, 0, 0)))
            if w1 != w0:
                put(w0, "erp/skus.csv", base)
            put(w1, "erp/skus.csv", off)
        else:
            put(w0, "erp/skus.csv", base)
        for e in (s["ean"], s["ean_previous"]):
            if e:
                put(w0, "erp/sku_ean.csv", dict(ean=e, sku_code=s["sku_code"]))
    comp_of = defaultdict(list)
    for bid, cid_, q in cat["bundle_components"]:
        comp_of[bid].append(cid_)
        put(max(sku_win[bid], sku_win[cid_]), "erp/bundle_components.csv",
            dict(bundle_sku_code=sku_code_of[bid], component_sku_code=sku_code_of[cid_], quantity=q))

    # ------------------------------------------------------------------ oferty i ceny
    for s in sk:
        w = sku_win[s["sku_id"]]
        put(w, "shop/offers.csv", dict(offer_code=s["shop_code"], sku_code=s["sku_code"]))
        if s["listed"]:
            put(w, "marketplace/offers.csv", dict(offer_code=s["offer_id"], sku_code=s["sku_code"]))

    def cand_ordinals(s):
        if not s["is_bundle"]:
            return list(g.price_hist[s["sku_id"]][0])
        lo = pr[s["product_id"] - 1]["launch_date"].toordinal()
        ords = {lo}
        for c in comp_of[s["sku_id"]]:
            ords.update(x for x in g.price_hist[c][0] if x > lo)
        return sorted(ords)

    for s in sk:
        i = s["sku_id"] - 1
        for ch, code in (("shop", s["shop_code"]), ("marketplace", s["offer_id"] if s["listed"] else "")):
            if not code:
                continue
            prev = None
            for od in cand_ordinals(s):
                net = H.net_from_gross(g.gross_for(i, od, ch))
                if net != prev:
                    d_ = dt.date.fromordinal(od)
                    put(winc(d_), f"{ch}/prices.csv", dict(offer_code=code, valid_from=d_.isoformat(),
                                                            list_price_net_pln=money(net)))
                    prev = net

    def promo_code(ch, pid):
        if not pid:
            return ""
        return pid if ch == "shop" else "MP-" + pid

    for p in promos:
        for ch in ("shop", "marketplace"):
            if p["channel_scope"] in ("all", ch):
                put(winc(p["valid_from"]), f"{ch}/promotions.csv",
                    dict(promotion_code=promo_code(ch, p["promo_id"]), promotion_name=p["name"],
                         valid_from=p["valid_from"].isoformat(), valid_to=p["valid_to"].isoformat()))

    # ------------------------------------------------------------------ numeracja zamówień i klientów
    nums, shop_n, mp_n = {}, 100000, 1000
    for o in orders:
        if o.get("forced_no"):
            nums[o["seq"]] = o["forced_no"]
        elif o["channel"] == "shop":
            shop_n += 1
            nums[o["seq"]] = f"SKL-{shop_n:06d}"
        else:
            mp_n += 1
            nums[o["seq"]] = f"MP-{mp_n:06d}"
    ex_no, n_case = {}, 0
    for o in orders:
        if o["order_type"] == "exchange":
            n_case += 1
            ex_no[o["seq"]] = f"RMA-{n_case:06d}"

    buyers, used_login = {}, defaultdict(list)      # (login, email) -> dane; login -> lista e-maili
    for o in orders:
        if o["channel"] == "marketplace" and o["buyer_login"]:
            key = (o["buyer_login"], o["email"])
            if key not in buyers:
                used_login[o["buyer_login"]].append(o["email"])
                n = len(used_login[o["buyer_login"]])
                ref = o["buyer_login"] if n == 1 else f"{o['buyer_login']}-{n}"
                buyers[key] = dict(ref=ref, first=o, ts=o["placed_utc"])

    def cust_ref(o):
        if o["channel"] == "shop":
            return f"K-{g.customers[o['customer']]['customer_id']:06d}" if o["customer"] is not None else ""
        return buyers[(o["buyer_login"], o["email"])]["ref"]

    # ------------------------------------------------------------------ zamówienia
    cnt_pay = defaultdict(int)
    ship_by_seq = {}
    for o in orders:
        ch, num = o["channel"], nums[o["seq"]]
        w_o = lwin(o["placed_utc"])
        if w_o is None:
            continue
        ordered = iso(o["placed_utc"])
        items_net = sum(it["unit_net"] * it["qty"] for it in o["items"])
        order_net = items_net - o["order_discount"]
        a = o["addr"]
        row = dict(order_number=num, order_type=o["order_type"], rma_case_number=ex_no.get(o["seq"], ""),
                   customer_ref=cust_ref(o), ordered_at=ordered, basket_discount_pln=money(o["order_discount"]),
                   shipping_fee_pln=money(o["shipping_net"]), order_net_pln=money(order_net),
                   delivery_name=o["rec_name"], delivery_phone=o["phone"], delivery_street=a["street"],
                   delivery_city=a["city"], delivery_postal_code=a["postal"], updated_at=ordered)
        # prowizja marketplace: cztery sposoby podania (FR-29)
        mode = "order"
        if ch == "marketplace":
            u = float(r.random())
            mode = "order" if u < 0.50 else "lines" if u < 0.80 else "both" if u < 0.995 else "none"
            if o["status"] == "anulowane" or o["order_type"] == "exchange":
                mode = "order"
            row["order_commission_net_pln"] = money(o["commission"]) if mode in ("order", "both") else ""
        else:
            row["guest_email"] = o["email"] if o["is_guest"] else ""
        put(w_o, f"{ch}/orders.csv", row)
        rates = H.COMM_RATE[o["source"]] if ch == "marketplace" else None
        for it in o["items"]:
            s = sk[it["sku_idx"]]
            offer = s["shop_code"] if ch == "shop" else s["offer_id"]
            disc = it["qty"] * (it["list_net"] - it["unit_net"])
            lr = dict(order_number=num, line_no=it["line_no"], offer_code=offer, quantity=it["qty"],
                      unit_price_net_pln=money(it["list_net"]), product_discount_pln=money(disc),
                      promotion_code=promo_code(ch, it["promo_id"]), updated_at=ordered)
            if o["exchange_for"]:
                src_o, src_it = o["exchange_for"]
                lr["original_order_number"] = nums[src_o["seq"]]
                lr["original_line_no"] = src_it["line_no"]
            if ch == "marketplace":
                if mode in ("lines", "both"):
                    cat_i = int(g.sku_cat[it["sku_idx"]]) - 1
                    lr["commission_net_pln"] = money(int(math.floor(it["unit_net"] * it["qty"] * rates[cat_i] + 0.5)))
            put(w_o, f"{ch}/order_lines.csv", lr)

        # historia statusów
        ev = [("placed", o["placed_utc"])]
        canc_t = None
        if o["paid_utc"] is not None:
            ev.append(("paid", o["paid_utc"]))
        method = o["payment_method"]
        if o["status"] == "anulowane":
            if o["paid_utc"] is None:
                t = o["placed_utc"] + dt.timedelta(minutes=int(r.integers(20, 2880)))
            else:
                t = o["paid_utc"] + dt.timedelta(minutes=int(r.integers(60, 2160)))
            ev.append(("cancelled", t))
            canc_t = t
        elif o.get("ship_date"):
            lower = o["paid_utc"] if (method in ONLINE_PAY and o["paid_utc"] is not None) else o["placed_utc"]
            ld = lower.astimezone(TZ).date()
            if o["ship_date"] == ld:
                h, mi = int(r.integers(14, 18)), int(r.integers(5, 55))
            else:
                h, mi = int(r.integers(8, 18)), int(r.integers(0, 60))
            sh = l2u(o["ship_date"], h, mi, int(r.integers(0, 60)))
            if sh <= lower:
                sh = lower + dt.timedelta(minutes=10)
            ev.append(("shipped", sh))
            if method == "pobranie" and o["paid_utc"] is not None:
                dl = o["paid_utc"] - dt.timedelta(minutes=int(r.integers(5, 40)))
            else:
                dl = l2u(o["deliver_date"], int(r.integers(9, 19)), int(r.integers(0, 60)), int(r.integers(0, 60)))
            ev.append(("delivered", dl))
            ship_by_seq[o["seq"]] = (sh, dl)
        for code, ts in ev:
            wk = lwin(ts)
            if wk is not None:
                put(wk, f"{ch}/order_status_history.csv",
                    dict(order_number=num, status_code=code, changed_at=iso(ts)))
        # płatność
        if o["paid_utc"] is not None:
            gross = ((order_net + o["shipping_net"]) * 123 + 50) // 100
            wk = lwin(o["paid_utc"])
            if gross > 0 and wk is not None:
                cnt_pay[ch] += 1
                pid = f"PAY-{cnt_pay[ch]:06d}" if ch == "shop" else f"MPAY-{cnt_pay[ch]:06d}"
                put(wk, f"{ch}/payments.csv", dict(payment_id=pid, order_number=num,
                                                   confirmed_at=iso(o["paid_utc"]), amount_gross_pln=money(gross)))
        # przekazanie do GB-11 / GB-12 (DEF-09: tylko zdarzenia mieszczące się w horyzoncie dostaw)
        canc_visible = canc_t is not None and lwin(canc_t) is not None
        if not canc_visible:
            sh_dl = ship_by_seq.get(o["seq"])
            cut_end = cuts[-1]
            sh_s = iso(sh_dl[0]) if sh_dl and sh_dl[0].astimezone(TZ).date() <= cut_end else ""
            dl_s = iso(sh_dl[1]) if sh_dl and sh_dl[1].astimezone(TZ).date() <= cut_end else ""
            for it in o["items"]:
                s = sk[it["sku_idx"]]
                GB11.append(dict(
                    channel_code=ch.upper(), order_number=num, order_type=o["order_type"], line_no=it["line_no"],
                    sku_code=s["sku_code"], offer_code=(s["shop_code"] if ch == "shop" else s["offer_id"]),
                    quantity=it["qty"], ordered_at=ordered, paid_at=iso(o["paid_utc"]) if o["paid_utc"] else "",
                    shipped_at=sh_s, delivered_at=dl_s, promised_delivery_on=o["promised"].isoformat(),
                    delivery_method=DELIVERY_CODE[o["delivery_method"]], delivery_voivodeship=a["voi"],
                    region_teryt=TERYT[a["voi"]]))
        if o["order_type"] == "exchange":
            src_o, src_it = o["exchange_for"]
            GB12.append(dict(case_number=ex_no[o["seq"]], channel_code=ch.upper(), order_number=nums[src_o["seq"]],
                             order_line_no=src_it["line_no"], sku_code=sk[src_it["sku_idx"]]["sku_code"], quantity=1,
                             case_type="complaint", resolution_code="replacement", fulfilment_method="exchange_order",
                             reported_on=(o["placed_utc"].astimezone(TZ).date() - ONE).isoformat(),
                             exchange_order_number=num, correction_net_pln=""))
        for tg in o["tags"]:
            EDGE.append((tg, ch.upper(), num, "|".join(str(it["line_no"]) for it in o["items"]),
                         "|".join(sk[it["sku_idx"]]["sku_code"] for it in o["items"])))
        if canc_visible and o["paid_utc"] is not None and lwin(o["paid_utc"]) is not None:
            n_case += 1
            canc = canc_t
            nets = [it["unit_net"] * it["qty"] for it in o["items"]]
            alloc = allocate_largest_remainder(o["order_discount"], nets)   # FR-01
            for it, ln_net, al in zip(o["items"], nets, alloc):
                corr = ln_net - al
                if corr <= 0:      # pozycja bezpłatna (np. gratis): brak korekty finansowej (DEF-02)
                    FREE.append(dict(channel_code=ch.upper(), order_number=num, order_line_no=it["line_no"],
                                     sku_code=sk[it["sku_idx"]]["sku_code"], quantity=it["qty"],
                                     reason="pozycja bezpłatna (wartość netto po rabatach 0,00 zł): brak korekty finansowej"))
                    continue
                GB12.append(dict(case_number=f"RMA-{n_case:06d}", channel_code=ch.upper(), order_number=num,
                                 order_line_no=it["line_no"], sku_code=sk[it["sku_idx"]]["sku_code"], quantity=it["qty"],
                                 case_type="payment_correction", resolution_code="refund",
                                 fulfilment_method="bank_transfer", reported_on=canc.astimezone(TZ).date().isoformat(),
                                 exchange_order_number="", correction_net_pln=money(corr)))

    # ------------------------------------------------------------------ klienci sklepu (SCD2 segmentu)
    first_eligible, n_scd2 = None, [0]

    def _scd2_change(row):
        cd = cuts[0] + dt.timedelta(days=int(r.integers(1, (cuts[1] - cuts[0]).days + 1)))
        ts = l2u(cd, int(r.integers(9, 17)), int(r.integers(0, 60)), 0)
        put(1, "shop/customers.csv", dict(row, segment="B2B", segment_since=cd.isoformat(), updated_at=iso(ts)))
        n_scd2[0] += 1

    for c in g.customers:
        rd = c["registered_utc"].astimezone(TZ).date()
        name_first, name_last = (c["first"], c["last"]) if c["ctype"] == "B2C" else ("", c["company"])
        row = dict(customer_ref=f"K-{c['customer_id']:06d}", email=c["email"], first_name=name_first,
                   last_name=name_last, phone=c["phone"], street=c["street"], city=c["city"],
                   postal_code=c["postal"], segment=c["ctype"], segment_since=rd.isoformat(),
                   updated_at=iso(c["registered_utc"]))
        put(winc(rd), "shop/customers.csv", row)
        if c["ctype"] == "B2C" and rd <= cuts[0]:
            if first_eligible is None:
                first_eligible = row
            if float(r.random()) < 0.008:
                _scd2_change(row)
    # DEF-05: każdy okres z co najmniej dwiema dostawami ma co najmniej jedną zmianę segmentu (SCD2)
    if n_scd2[0] == 0 and first_eligible is not None:
        _scd2_change(first_eligible)
    for key, bu in buyers.items():
        fo = bu["first"]
        fd = fo["placed_utc"].astimezone(TZ).date()
        nm = fo["rec_name"]
        if fo["ctype"] == "B2C":
            first, _, last = nm.partition(" ")
        else:
            first, last = "", nm
        masked = float(r.random()) < 0.35
        a = fo["addr"]
        put(winc(fd), "marketplace/customers.csv",
            dict(customer_ref=bu["ref"], email="" if masked else fo["email"], first_name=first, last_name=last,
                 phone=fo["phone"], street=a["street"], city=a["city"], postal_code=a["postal"],
                 segment=fo["ctype"], segment_since=fd.isoformat(), updated_at=iso(fo["placed_utc"])))

    # ------------------------------------------------------------------ przykłady z etapów 4-7 (SKL-000123 itd.)
    demo = start <= dt.date(2026, 8, 1) and end >= dt.date(2026, 11, 5)
    if demo:
        _demo(H, F, put, case, GB11, nW, winc, cat, cuts)

    # ------------------------------------------------------------------ przypadki kontrolne (błędy)
    _controls(H, P, cat, sk, put, case, cuts, winc, sku_code_of, orders, nums, F, GB11)

    # ------------------------------------------------------------------ zapis dostaw
    delivery_days = []
    for k in range(nW):
        day = cuts[k].isoformat()
        delivery_days.append(day)
        d = os.path.join(out, "dostawy", day)
        for src, files in SCHEMA.items():
            for fn, header in files.items():
                _write(os.path.join(d, src, fn), header, F[k].get(f"{src}/{fn}", []))
            if k == 0:
                _write(os.path.join(d, src, "control_cases.csv"), CONTROL, CC.get(src, []))
        write_manifest(d, day, seed, H.GENERATOR_VERSION)

    # ------------------------------------------------------------------ dostawy negatywne (błędy całego pliku/dostawy)
    _negative(H, out, sk, cuts, seed)

    # ------------------------------------------------------------------ przekazanie
    pk = os.path.join(out, "przekazanie")
    h11 = ["channel_code", "order_number", "order_type", "line_no", "sku_code", "offer_code", "quantity", "ordered_at",
           "paid_at", "shipped_at", "delivered_at", "promised_delivery_on", "delivery_method", "delivery_voivodeship",
           "region_teryt"]
    _write(os.path.join(pk, "GB-11_zamowienia_do_paczek.csv"), h11, GB11)
    h12 = ["case_number", "channel_code", "order_number", "order_line_no", "sku_code", "quantity", "case_type",
           "resolution_code", "fulfilment_method", "reported_on", "exchange_order_number", "correction_net_pln"]
    _write(os.path.join(pk, "GB-12_sprawy_do_wygenerowania.csv"), h12, GB12)
    costs = []
    for sid, vf, vt, c in cat["cost_rows"]:
        costs.append(dict(sku_code=sku_code_of[sid], valid_from=vf.isoformat(), unit_cost_net_pln=money(c),
                          has_receipts="true", uwaga="koszt jednostkowy do odtworzenia z przyjęć (średnia ważona)"))
    for s in sk:
        if s["edge_case"] == "MISSING_COST":
            costs.append(dict(sku_code=s["sku_code"], valid_from="", unit_cost_net_pln="", has_receipts="false",
                              uwaga="NIE generować przyjęć: przypadek kontrolny RZ-02 (brak wersji kosztu)"))
    if demo:
        for sc, vf, c in (("SKU-A", "2026-09-01", "30.00"), ("SKU-A", "2026-10-15", "32.00"),
                          ("SKU-B", "2026-08-01", "60.00"), ("SKU-C", "2026-08-01", "12.00")):
            costs.append(dict(sku_code=sc, valid_from=vf, unit_cost_net_pln=c, has_receipts="true",
                              uwaga="przykład z etapu 4 (PZ-1015-A: 10 szt. po 34,00 zmienia koszt A z 30,00 na 32,00)"))
    _write(os.path.join(pk, "GB-11_koszty_sku.csv"),
           ["sku_code", "valid_from", "unit_cost_net_pln", "has_receipts", "uwaga"], costs)
    _write(os.path.join(pk, "GB-12_pozycje_bez_korekty.csv"),
           ["channel_code", "order_number", "order_line_no", "sku_code", "quantity", "reason"], FREE)   # DEF-08: komplet
    seen = {}
    for tg, chn, num, lns, scs in EDGE:
        seen.setdefault(tg, (tg, chn, num, lns, scs))
    _write(os.path.join(pk, "przypadki_brzegowe.csv"), ["tag", "channel_code", "order_number", "line_nos", "sku_codes"],
           [dict(tag=v[0], channel_code=v[1], order_number=v[2], line_nos=v[3], sku_codes=v[4]) for v in seen.values()])

    stats = dict(delivery_days=delivery_days, orders=len(orders), gb11_rows=len(GB11), gb12_rows=len(GB12),
                 demo=demo, deliveries=nW)
    return stats


# ======================================================================================
# Przykłady z kontraktu: SKL-000123, SKL-000125, MP-000777 (dane syntetyczne z etapów 4-7)
# ======================================================================================
def allocate_largest_remainder(total, weights):
    """FR-01: podział kwoty (grosze) proporcjonalnie do wag metodą największych reszt; suma = total."""
    W = sum(weights)
    if total <= 0 or W <= 0:
        return [0] * len(weights)
    base = [total * w // W for w in weights]
    rest = total - sum(base)
    order = sorted(range(len(weights)), key=lambda i: (-(total * weights[i] % W), i))
    for i in order[:rest]:
        base[i] += 1
    return base


def _demo(H, F, put, case, GB11, nW, winc, cat, cuts):
    iso, l2u, TZ = H.iso_local, H.local_to_utc, H.TZ
    D = dt.date
    ts = lambda s: s  # czas wpisany jawnie z przesunięciem
    brand = cat["brand_codes"][0]
    for pc, nm, cc in (("P-A", "Słuchawki demo A", "SLU-01"), ("P-B", "Słuchawki demo B", "SLU-01"),
                       ("P-C", "Kabel demo C", "KAB-01")):
        put(0, "erp/products.csv", dict(product_code=pc, product_name=nm, category_code=cc, brand_code=brand))
    for sc, pc, vn, upd, ean in (("SKU-A", "P-A", "Słuchawki demo A, czarne", "2026-09-01T08:00:00+02:00", "590123412345"),
                                 ("SKU-B", "P-B", "Słuchawki demo B, białe", "2026-08-01T08:00:00+02:00", "590123412346"),
                                 ("SKU-C", "P-C", "Kabel demo C, 1 m", "2026-08-01T08:00:00+02:00", "590123412347")):
        put(0, "erp/skus.csv", dict(sku_code=sc, product_code=pc, variant_name=vn, is_bundle="false", is_seasonal="false",
                                    is_active="true", withdrawn_on="", updated_at=upd))
        put(0, "erp/sku_ean.csv", dict(ean=H.ean13(ean), sku_code=sc))
    for ch, offers in (("shop", (("OF-A", "SKU-A", "2026-09-01", "50.00"), ("OF-B", "SKU-B", "2026-08-01", "100.00"))),
                       ("marketplace", (("MP-A", "SKU-A", "2026-09-01", "80.00"), ("MP-C", "SKU-C", "2026-08-01", "20.00")))):
        for oc, sc, vf, pr_ in offers:
            put(0, f"{ch}/offers.csv", dict(offer_code=oc, sku_code=sc))
            put(0, f"{ch}/prices.csv", dict(offer_code=oc, valid_from=vf, list_price_net_pln=pr_))
    put(0, "shop/promotions.csv", dict(promotion_code="DEMO-10", promotion_name="Demo: rabat produktowy 10 zł",
                                       valid_from="2026-10-01", valid_to="2026-10-31"))
    put(0, "shop/customers.csv", dict(customer_ref="K-501", email="klient501@example.test", first_name="Jan",
                                      last_name="Demo", city="Kraków", postal_code="30-001", segment="B2C",
                                      segment_since="2026-01-10", updated_at="2026-10-14T23:45:00+02:00"))
    if nW == 3:
        put(1, "shop/customers.csv", dict(customer_ref="K-501", email="klient501@example.test", first_name="Jan",
                                          last_name="Demo", city="Kraków", postal_code="30-001", segment="B2B",
                                          segment_since="2026-11-01", updated_at="2026-11-01T08:00:00+01:00"))
    put(winc(D(2026, 11, 5)), "marketplace/customers.csv",
        dict(customer_ref="kupujacy-501", email="", first_name="", last_name="Kupujący 501", city="Kraków",
             postal_code="30-001", segment="B2C", segment_since="2026-11-05", updated_at="2026-11-05T09:59:00+01:00"))

    def full(ch, num, cust, gmail, ordered, basket, ship, net, comm, lines, pay, statuses, city, postal):
        w = winc(D.fromisoformat(ordered[:10]))
        row = dict(order_number=num, order_type="sale", customer_ref=cust, ordered_at=ordered, basket_discount_pln=basket,
                   shipping_fee_pln=ship, order_net_pln=net, delivery_city=city, delivery_postal_code=postal,
                   updated_at=ordered)
        if ch == "shop":
            row["guest_email"] = gmail
        else:
            row["order_commission_net_pln"] = comm
        put(w, f"{ch}/orders.csv", row)
        for ln, oc, q, pr_, dsc, promo in lines:
            put(w, f"{ch}/order_lines.csv", dict(order_number=num, line_no=ln, offer_code=oc, quantity=q,
                                                  unit_price_net_pln=pr_, product_discount_pln=dsc,
                                                  promotion_code=promo, updated_at=ordered))
        pid, pts, gross = pay
        put(winc(D.fromisoformat(pts[:10])), f"{ch}/payments.csv",
            dict(payment_id=pid, order_number=num, confirmed_at=pts, amount_gross_pln=gross))
        for code, t in statuses:
            put(winc(D.fromisoformat(t[:10])), f"{ch}/order_status_history.csv",
                dict(order_number=num, status_code=code, changed_at=t))
            if code in ("shipped",):
                pass
        sh = [t for c_, t in statuses if c_ == "shipped"][0]
        dl = [t for c_, t in statuses if c_ == "delivered"][0]
        for ln, oc, q, pr_, dsc, promo in lines:
            sc = {"OF-A": "SKU-A", "OF-B": "SKU-B", "MP-A": "SKU-A", "MP-C": "SKU-C"}[oc]
            GB11.append(dict(channel_code=ch.upper(), order_number=num, order_type="sale", line_no=ln, sku_code=sc,
                             offer_code=oc, quantity=q, ordered_at=ordered, paid_at=pts, shipped_at=sh, delivered_at=dl,
                             promised_delivery_on=dl[:10], delivery_method="courier", delivery_voivodeship="małopolskie",
                             region_teryt="12"))

    full("shop", "SKL-000123", "K-501", "", "2026-10-14T23:50:00+02:00", "20.00", "0.00", "180.00", "",
         [(1, "OF-A", 2, "50.00", "0.00", ""), (2, "OF-B", 1, "100.00", "0.00", "")],
         ("PAY-9001", "2026-10-15T00:20:00+02:00", "221.40"),
         [("placed", "2026-10-14T23:50:00+02:00"), ("paid", "2026-10-15T00:20:00+02:00"),
          ("shipped", "2026-10-15T13:10:00+02:00"), ("delivered", "2026-10-17T11:00:00+02:00")], "Kraków", "30-001")
    full("shop", "SKL-000125", "", "gosc125@example.test", "2026-10-21T13:40:00+02:00", "14.00", "0.00", "126.00", "",
         [(1, "OF-A", 2, "50.00", "0.00", ""), (2, "OF-A", 1, "50.00", "10.00", "DEMO-10")],
         ("PAY-9005", "2026-10-21T14:00:00+02:00", "154.98"),
         [("placed", "2026-10-21T13:40:00+02:00"), ("paid", "2026-10-21T14:00:00+02:00"),
          ("shipped", "2026-10-21T16:00:00+02:00"), ("delivered", "2026-10-23T11:00:00+02:00")], "Poznań", "60-001")
    full("marketplace", "MP-000777", "kupujacy-501", "", "2026-11-05T10:00:00+01:00", "0.00", "0.00", "100.00", "10.00",
         [(1, "MP-A", 1, "80.00", "0.00", ""), (2, "MP-C", 1, "20.00", "0.00", "")],
         ("MPAY-9010", "2026-11-05T10:05:00+01:00", "123.00"),
         [("placed", "2026-11-05T10:00:00+01:00"), ("paid", "2026-11-05T10:05:00+01:00"),
          ("shipped", "2026-11-06T12:00:00+01:00"), ("delivered", "2026-11-09T12:00:00+01:00")], "Kraków", "30-001")


# ======================================================================================
# Celowo błędne rekordy (przypadki kontrolne) – po jednym na kod błędu źródła
# ======================================================================================
def _controls(H, P, cat, sk, put, case, cuts, winc, sku_code_of, orders, nums, F, GB11):
    iso, l2u = H.iso_local, H.local_to_utc
    money = H.money
    day = cuts[0] - dt.timedelta(days=5)          # dzień w pierwszej dostawie
    ordered = iso(l2u(day, 10, 0, 0))
    pr = cat["products"]
    ok = [s for s in sk if not s["is_bundle"] and s["edge_case"] == "" and pr[s["product_id"] - 1]["discontinued_date"] is None
          and pr[s["product_id"] - 1]["launch_date"] <= P["start"]]
    ok_shop = ok[0]["shop_code"]
    ok_mp = next(s["offer_id"] for s in ok if s["listed"])
    cityrow = dict(delivery_city="Łódź", delivery_postal_code="90-001")

    # GB-09: marketplace wymaga rzeczywistego klucza także dla kontroli B/RZ.
    buyers = F[0].get("marketplace/customers.csv", [])
    if not buyers:
        put(0, "marketplace/customers.csv", dict(customer_ref="test-mp-001", segment="B2C",
            segment_since=day.isoformat(), updated_at=ordered))
    control_ref = F[0]["marketplace/customers.csv"][0]["customer_ref"]

    def orow(ch, num, net="100.00", typ="sale", rma="", cust="", ord_=None, comm=""):
        r_ = dict(order_number=num, order_type=typ, rma_case_number=rma, customer_ref=cust, ordered_at=ord_ if ord_ is not None else ordered,
                  basket_discount_pln="0.00", shipping_fee_pln="0.00", order_net_pln=net, updated_at=ordered, **cityrow)
        if ch == "shop":
            r_["guest_email"] = "kontrola@example.test"
        else:
            r_["customer_ref"] = cust or control_ref
            r_["order_commission_net_pln"] = comm
        return r_

    def lrow(ch, num, offer=None, ln=1, price="100.00", comm="", **kw):
        r_ = dict(order_number=num, line_no=ln, offer_code=offer or (ok_shop if ch == "shop" else ok_mp), quantity=1,
                  unit_price_net_pln=price, product_discount_pln="0.00", updated_at=ordered)
        if ch == "marketplace":
            r_["commission_net_pln"] = comm
        r_.update(kw)
        return r_

    w0 = 0
    for ch in ("shop", "marketplace"):
        f_o, f_l, f_p, f_s = f"{ch}/orders.csv", f"{ch}/order_lines.csv", f"{ch}/payments.csv", f"{ch}/order_status_history.csv"
        px = "ERR-" if ch == "shop" else "ERR-MP-"
        # T-02 zły typ (data)
        n = px + "T02-001"
        put(w0, f_o, orow(ch, n, ord_="15/10/2026 23:50")); case(ch, "orders.csv", n, "T-02", "ordered_at nie jest czasem ISO 8601")
        # T-03 puste pole wymagane
        n = px + "T03-001"
        put(w0, f_o, orow(ch, n, net="")); case(ch, "orders.csv", n, "T-03", "puste order_net_pln (pole wymagane)")
        # T-04 ten sam klucz, różna treść
        n = px + "T04-001"
        put(w0, f_o, orow(ch, n, net="100.00")); put(w0, f_o, orow(ch, n, net="101.00"))
        case(ch, "orders.csv", n, "T-04", "dwa wiersze z tym samym order_number i różną treścią")
        # T-05 wartość spoza listy
        n = px + "T05-001"
        put(w0, f_o, orow(ch, n, typ="return")); case(ch, "orders.csv", n, "T-05", "order_type spoza listy sale/exchange")
        # RZ-08 identyczne powtórzenie
        n = px + "RZ08-001"
        put(w0, f_o, orow(ch, n)); put(w0, f_o, orow(ch, n)); put(w0, f_l, lrow(ch, n))
        case(ch, "orders.csv", n, "RZ-08", "identyczny wiersz powtórzony w pliku")
        # RZ-07 suma pozycji różna od order_net
        n = px + "RZ07-001"
        put(w0, f_o, orow(ch, n, net="105.00")); put(w0, f_l, lrow(ch, n))
        case(ch, "orders.csv", n, "RZ-07", "order_net_pln 105,00 przy pozycjach na 100,00")
        # B-07 wymiana bez sprawy i pozycji pierwotnej
        n = px + "B07-001"
        put(w0, f_o, orow(ch, n, net="0.00", typ="exchange")); put(w0, f_l, lrow(ch, n, price="0.00", product_discount_pln="0.00"))
        case(ch, "orders.csv", n, "B-07", "wymiana bez rma_case_number i bez pozycji pierwotnej")
        # B-01 pozycja, płatność i status bez zamówienia
        n = px + "B01-ORPHAN"
        put(w0, f_l, lrow(ch, n)); case(ch, "order_lines.csv", f"{n}|1", "B-01", "pozycja bez zamówienia")
        put(w0, f_p, dict(payment_id=px + "PAY-B01", order_number=n, confirmed_at=ordered, amount_gross_pln="123.00"))
        case(ch, "payments.csv", px + "PAY-B01", "B-01", "płatność bez zamówienia")
        put(w0, f_s, dict(order_number=n, status_code="placed", changed_at=ordered))
        case(ch, "order_status_history.csv", f"{n}|placed|{ordered}", "B-01", "status bez zamówienia")
        # B-02 nieznany status
        n = px + "B02-001"
        put(w0, f_o, orow(ch, n)); put(w0, f_l, lrow(ch, n))
        put(w0, f_s, dict(order_number=n, status_code="returned", changed_at=ordered))
        case(ch, "order_status_history.csv", f"{n}|returned|{ordered}", "B-02", "status spoza listy placed/paid/shipped/delivered/cancelled")
        # RZ-01 nieznany kod oferty
        n = px + "RZ01-001"
        put(w0, f_o, orow(ch, n)); put(w0, f_l, lrow(ch, n, offer="OFERTA-NIEZNANA-1"))
        case(ch, "order_lines.csv", f"{n}|1", "RZ-01", "kod oferty nieobecny w offers.csv")
        put(w0, f"{ch}/offers.csv", dict(offer_code="ERR-OFERTA-RZ01", sku_code="ERR-SKU-NIEZNANE"))
        case(ch, "offers.csv", "ERR-OFERTA-RZ01", "RZ-01", "oferta wskazuje nieznane SKU")
        # RZ-02 brak wersji kosztu (zależy od GB-11)
        miss = [s for s in sk if s["edge_case"] == "MISSING_COST"]
        if miss:
            fo = _first_line_of_sku(orders, nums, ch, miss, sk)
            if fo:
                case(ch, "order_lines.csv", fo, "RZ-02",
                     "SKU bez przyjęć w GB-11 (plik przekazanie/GB-11_koszty_sku.csv: has_receipts=false); sprawdza etap 7, nie walidator GB-10")
        if ch == "marketplace":
            n = px + "RZ10-001"
            put(w0, f_o, orow(ch, n, comm="12.00")); put(w0, f_l, lrow(ch, n, comm="5.00")); put(w0, f_l, lrow(ch, n, ln=2, comm="5.00", price="0.00"))
            # suma pozycji = 10.00, zamówienie = 12.00; druga pozycja 0,00 zł tylko po to, by mieć dwie prowizje
            F[w0][f_o][-1]["order_net_pln"] = "100.00"
            case(ch, "orders.csv", n, "RZ-10", "prowizja zamówienia 12,00 różna od sumy prowizji pozycji 10,00")

    # ERP: katalog
    put(0, "erp/categories.csv", dict(category_code="ERR-CAT-T02", category_name="Kontrola T-02", is_active="tak", parent_category_code="", slow_moving_days=90))
    case("erp", "categories.csv", "ERR-CAT-T02", "T-02", "is_active nie jest flagą true/false")
    put(0, "erp/categories.csv", dict(category_code="ERR-CAT-T03", category_name="", is_active="true"))
    case("erp", "categories.csv", "ERR-CAT-T03", "T-03", "puste category_name (pole wymagane)")
    put(0, "erp/categories.csv", dict(category_code="ERR-CAT-T04", category_name="Kontrola T-04 A", is_active="true"))
    put(0, "erp/categories.csv", dict(category_code="ERR-CAT-T04", category_name="Kontrola T-04 B", is_active="true"))
    case("erp", "categories.csv", "ERR-CAT-T04", "T-04", "ten sam category_code z różną treścią")
    put(0, "erp/categories.csv", dict(category_code="ERR-CAT-B12", category_name="Kontrola B-12", is_active="true", parent_category_code="ERR-NIE-MA-TAKIEJ"))
    case("erp", "categories.csv", "ERR-CAT-B12", "B-12", "kategoria nadrzędna nie istnieje")
    put(0, "erp/products.csv", dict(product_code="ERR-PRD-B12A", product_name="Kontrola B-12 (kategoria)", category_code="ERR-NIE-MA-TAKIEJ", brand_code=cat["brand_codes"][0]))
    case("erp", "products.csv", "ERR-PRD-B12A", "B-12", "produkt wskazuje nieistniejącą kategorię")
    put(0, "erp/products.csv", dict(product_code="ERR-PRD-B12B", product_name="Kontrola B-12 (marka)", category_code="SLU-01", brand_code="ZZZ"))
    case("erp", "products.csv", "ERR-PRD-B12B", "B-12", "produkt wskazuje nieistniejącą markę")
    base_updated = iso(l2u(day, 8, 0, 0))
    put(0, "erp/skus.csv", dict(sku_code="ERR-SKU-T02", product_code="PRD-00001", variant_name="Kontrola T-02", is_bundle="może", is_seasonal="false", is_active="true", updated_at=base_updated))
    case("erp", "skus.csv", "ERR-SKU-T02", "T-02", "is_bundle nie jest flagą")
    put(0, "erp/skus.csv", dict(sku_code="ERR-SKU-T03", product_code="PRD-00001", variant_name="", is_bundle="false", is_seasonal="false", is_active="true", updated_at=base_updated))
    case("erp", "skus.csv", "ERR-SKU-T03", "T-03", "puste variant_name (pole wymagane)")
    for v in ("A", "B"):
        put(0, "erp/skus.csv", dict(sku_code="ERR-SKU-T04", product_code="PRD-00001", variant_name=f"Kontrola T-04 {v}", is_bundle="false", is_seasonal="false", is_active="true", updated_at=base_updated))
    case("erp", "skus.csv", "ERR-SKU-T04", "T-04", "ten sam sku_code z różną treścią")
    put(0, "erp/skus.csv", dict(sku_code="ERR-SKU-B12", product_code="ERR-NIE-MA-PRODUKTU", variant_name="Kontrola B-12", is_bundle="false", is_seasonal="false", is_active="true", updated_at=base_updated))
    case("erp", "skus.csv", "ERR-SKU-B12", "B-12", "SKU wskazuje nieistniejący produkt")
    put(0, "erp/bundle_components.csv", dict(bundle_sku_code=ok[0]["sku_code"], component_sku_code="ERR-SKU-NIE-MA", quantity=1))
    case("erp", "bundle_components.csv", f"{ok[0]['sku_code']}|ERR-SKU-NIE-MA", "B-12", "składnik zestawu to nieistniejące SKU")
    put(0, "erp/sku_ean.csv", dict(ean="5901234123450", sku_code=ok[0]["sku_code"]))
    case("erp", "sku_ean.csv", "5901234123450", "T-02", "EAN z błędną cyfrą kontrolną")


def _first_line_of_sku(orders, nums, ch, miss, sk):
    ids = {s["sku_id"] for s in miss}
    for o in orders:
        if o["channel"] != ch or o["order_type"] != "sale":
            continue
        for it in o["items"]:
            if sk[it["sku_idx"]]["sku_id"] in ids:
                return f"{nums[o['seq']]}|{it['line_no']}"
    return None


# ======================================================================================
# Dostawy negatywne: T-01 (brak kolumny), T-06 (zły skrót/liczba wierszy), T-07 (brak "synthetic")
# ======================================================================================
def _negative(H, out, sk, cuts, seed):
    iso, l2u = H.iso_local, H.local_to_utc
    day = (cuts[-1] + dt.timedelta(days=1)).isoformat()
    ok = next(s for s in sk if not s["is_bundle"])
    ts = iso(l2u(cuts[-1], 10, 0, 0))
    o = dict(order_number="ERR-NEG-001", order_type="sale", guest_email="negatywny@example.test", ordered_at=ts,
             basket_discount_pln="0.00", shipping_fee_pln="0.00", order_net_pln="10.00", updated_at=ts)
    l_ = dict(order_number="ERR-NEG-001", line_no=1, offer_code=ok["shop_code"], quantity=1, unit_price_net_pln="10.00",
              product_discount_pln="0.00", updated_at=ts)
    for code, title, kind in (("T-01", "brak_wymaganej_kolumny", "col"), ("T-06", "zly_skrot_pliku", "hash"),
                              ("T-07", "manifest_bez_synthetic", "synth")):
        root = os.path.join(out, "testy_negatywne", f"{code}_{title}")
        d = os.path.join(root, "dostawy", day)
        header = [c for c in SHOP_ORDERS if not (kind == "col" and c == "order_net_pln")]
        _write(os.path.join(d, "shop", "orders.csv"), header, [o])
        _write(os.path.join(d, "shop", "order_lines.csv"), SHOP_LINES, [l_])
        _write(os.path.join(d, "shop", "control_cases.csv"), CONTROL,
               [dict(source_system="shop", file="orders.csv" if kind != "synth" else "manifest.json", record_key="(cały plik)" if kind != "synth" else "(cała dostawa)",
                     expected_code=code, description={"col": "w nagłówku brakuje order_net_pln: odrzucony cały plik, błąd krytyczny przebiegu",
                                                      "hash": "skrót SHA-256 pliku inny niż w manifeście: odrzucony cały plik",
                                                      "synth": "manifest bez \"synthetic\": true: odrzucona cała dostawa"}[kind])])
        write_manifest(d, day, seed, H.GENERATOR_VERSION, synthetic=(None if kind == "synth" else True))
        if kind == "hash":
            p = os.path.join(d, "shop", "orders.csv")
            with open(p, "a", encoding="utf-8", newline="") as f:
                f.write("\n")  # plik zmieniony po policzeniu skrótu
            # po dopisaniu pustej linii liczba wierszy i skrót nie zgadzają się z manifestem
