"""Kontrole plików po ponownym odczycie. Ilości i pieniądze w sztukach i groszach."""

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from common import CARRIERS, WH, ZONE, require
from parcels import REFERENCE, allocate, plan

CODES = set(
    "B-04 B-05 B-08 B-09 B-13 B-14 B-15 RZ-01 RZ-03 RZ-05 RZ-06 RZ-08 RZ-09 T-02 T-03 T-04 T-05".split()
)


def cents(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"[0-9]+\.[0-9]{2}", value)
        and len(value.split(".")[0].lstrip("0")) <= 12,
        f"Kwota numeric(14,2): {value!r}",
    )
    return int(Decimal(value) * 100)


def carrier_cost(value, billed=False):
    if value is None:
        require(not billed, "Brak wystawionego kosztu paczki")
        return None
    return cents(value)


def on_time(replies):
    return bool(replies) and all(
        r["delivered_at"]
        and datetime.fromisoformat(r["delivered_at"]).astimezone(ZONE).date().isoformat()
        <= r["promised_delivery_on"]
        for r in replies
    )


class Cases:
    def __init__(self, stats):
        self.stats = stats
        self.found = {}
        self.listed = []

    def hit(self, code, path, key):
        require(code in CODES and code not in self.found, "Dodatkowy błąd " + code)
        self.found[code] = (*path.split("/"), key)
        self.stats[code] += 1

    def close_day(self, d, before):
        today = []
        for path, rows in d.items():
            if path.endswith("/control_cases.csv"):
                for source, name, key, code, description in rows:
                    require(
                        path == source + "/control_cases.csv"
                        and description.strip()
                        and source + "/" + name in d,
                        "Źródło kontroli " + code,
                    )
                    today.append((source, name, key, code))
                self.listed.extend(rows)
        expected = [(*self.found[k], k) for k in self.found.keys() - before]
        require(sorted(today) == sorted(expected), f"Przypadki w dostawie {today} != {expected}")


class Logistics:
    def __init__(self, src, seed):
        self.src = src
        self.schedule = plan(src, seed)
        self.replies = {}
        self.final = {}
        self.parts = defaultdict(dict)
        self.expected = Counter()
        self.actual = Counter()
        for orders in src.dispatch.values():
            for o, items in orders:
                for line, _, _, n in items:
                    self.expected[o["channel_code"], o["order_number"], line] += n

    def day(self, day, d, cases):
        expected = {p: (o, items, w) for p, o, items, w in self.schedule[day]}
        lines, units, used = set(), set(), Counter()
        rows = d.get("erp/shipments.csv", [])
        raw = list(map(tuple, d.get("erp/shipment_lines.csv", [])))
        for pid, ch, num, w, carrier, method, split in rows:
            if pid == "ERR-P-QTY":
                require(
                    day == min(self.src.dispatch)
                    and any(
                        r[0].startswith("P-") and r[1:] == [ch, num, w, carrier, method, split] for r in rows
                    ),
                    "Paczka B-04",
                )
                bad = [r for r in raw if r[0] == pid]
                require(
                    len(bad) == 1 and bad[0][2] == "1" and (ch, num, int(bad[0][1])) in self.expected, "B-04"
                )
                raw.remove(bad[0])
                # Wszystkie poprawne ilości muszą już wyczerpać zamówienie (finish).
                cases.hit("B-04", "erp/shipment_lines.csv", pid + "|" + bad[0][1])
                continue
            require(pid in expected, "Nadmiarowa paczka " + pid)
            o, items, planned_wh = expected.pop(pid)
            require(
                (ch, num, w, method, split)
                == (
                    o["channel_code"],
                    o["order_number"],
                    planned_wh,
                    o["delivery_method"],
                    o.get("split_reason", ""),
                )
                and carrier in CARRIERS
                and carrier == o.get("carrier", carrier),
                "Dane paczki " + pid,
            )
            for line, sku, _, n in items:
                lines.add((pid, str(line), str(n)))
                self.actual[ch, num, line] += n
                if "carrier" in o:
                    self.parts[num].setdefault(pid, {})[line] = n
                for part, mult in self.src.bundles.get(sku, [(sku, 1)]):
                    used[w, part] += n * mult
                if sku in self.src.serial:
                    units.update((sku, f"SN-{pid}-{line}-{i}", pid, str(line)) for i in range(1, n + 1))
            for stamp in {o["shipped_at"], o["delivered_at"]} - {""}:
                self.replies[pid, stamp] = (carrier, o)
        require(not expected, "Brak paczek")
        require(len(raw) == len(lines) and set(raw) == lines, "shipment_lines " + day)
        actual = d.get("erp/item_units.csv", [])
        require(len(actual) == len(units) and set(map(tuple, actual)) == units, "item_units " + day)
        for r in d.get("carrier/shipment_status.jsonl", []):
            pid, stamp = r["shipment_id"], r["response_at"]
            key = pid + "|" + stamp
            require(stamp[:10] == day, key)
            if pid == "ERR-PARCEL":
                require(
                    day == self.src.start
                    and (pid, stamp) not in self.replies
                    and r["carrier_code"] in CARRIERS
                    and r["shipped_at"] == stamp
                    and r["delivered_at"] is None
                    and r["cost_net_pln"] is None,
                    "B-15",
                )
                cases.hit("B-15", "carrier/shipment_status.jsonl", key)
                continue
            require((pid, stamp) in self.replies, "Odpowiedź bez paczki " + key)
            wms, o = self.replies.pop((pid, stamp))
            final = stamp == o["delivered_at"]
            cost = carrier_cost(r["cost_net_pln"], billed=final)
            require((cost is not None) == final, "Harmonogram naliczenia kosztu " + pid)
            require(
                r["shipped_at"] == o["shipped_at"]
                and r["region"] == o["region_teryt"]
                and r["promised_delivery_on"] == o["promised_delivery_on"],
                key,
            )
            if r["carrier_code"] != wms:
                require(final and pid.startswith("P-") and r["carrier_code"] in CARRIERS, key)
                cases.hit("RZ-05", "carrier/shipment_status.jsonl", key)
            if r["delivered_at"] != (stamp if final else None):
                require(
                    final
                    and pid.startswith("P-")
                    and r["delivered_at"]
                    == (datetime.fromisoformat(o["shipped_at"]) - timedelta(seconds=1)).isoformat(),
                    key,
                )
                cases.hit("B-08", "carrier/shipment_status.jsonl", key)
            if final and "cost" in o:
                require(r["cost_net_pln"] == o["cost"], "Koszt referencyjny " + pid)
                self.final[pid] = r
        return used

    def finish(self):
        require(
            not self.replies and self.expected == self.actual, "Brak odpowiedzi albo bilans ilości paczek"
        )
        report = {}
        for orders in self.src.dispatch.values():
            for order, items in orders:
                num = order["order_number"]
                if order["channel_code"] != "SHOP" or num not in REFERENCE:
                    continue
                parts = self.parts[num]
                states = [self.final[pid] for pid in parts]
                require(
                    len(states) == 2
                    and on_time(states)
                    and min(r["shipped_at"] for r in states) == order["shipped_at"]
                    and max(r["delivered_at"] for r in states) == order["delivered_at"],
                    "Terminowość " + num,
                )
                weights = {line: self.src.demo_prices[num, line] for line, *_ in items}
                discount = allocate(self.src.demo_basket[num], weights)
                unit = {line: Decimal(weights[line] - discount[line]) / n for line, _, _, n in items}
                charges = Counter()
                for pid, quantities in parts.items():
                    amount = cents(self.final[pid]["cost_net_pln"])
                    charges.update(allocate(amount, {k: v * unit[k] for k, v in quantities.items()}))
                require(
                    charges == ({1: 1200, 2: 1000} if num == "SKL-000123" else {1: 1700, 2: 400}),
                    "Alokacja FR-29 " + num,
                )
                report[num] = dict(
                    parcels=parts,
                    cost_cents_by_line=dict(charges),
                    all_on_time=True,
                    costs={pid: self.final[pid]["cost_net_pln"] for pid in parts},
                )
        require(set(report) == set(self.src.demo_basket), "Brak scenariusza referencyjnego")
        return report


class Balance:
    """Stan oczekiwany liczony z operacji. Migawki nigdy nie zasilają kolejnego dnia."""

    def __init__(self, src, schedule):
        self.src = src
        self.qty = Counter()
        self.opening = Counter()
        self.initialized = set()
        self.costs = {}
        self.changes = defaultdict(dict)
        self.moved = 0
        self.issued = 0
        self.received = 0
        self.checked = 0
        self.rids = set()
        for parcels in schedule.values():
            for _, _, items, w in parcels:
                for _, sku, _, n in items:
                    for part, mult in src.bundles.get(sku, [(sku, 1)]):
                        if part in src.missing:
                            self.opening[w, part] += n * mult
        for sku, versions in src.costs.items():
            for day, cost in sorted(versions.items()):
                if max(day, src.start) < src.skus[sku][1]:
                    self.changes[max(day, src.start)][sku] = cost
        first = src.catalog(src.start)
        self.zero = next(s for s in first if s in src.costs and s != "SKU-A")
        self.absent = next(s for s in first if s in src.missing or s in src.bundles)

    def transfer(self, sku, dest, n):
        self.qty[WH[0], sku] -= n
        self.qty[dest, sku] += n
        self.moved += n

    def day(self, day, d, used, cases):
        src = self.src
        active = set(src.catalog(day)) if day <= src.end else set()
        for sku in (active & src.missing) - self.initialized:
            self.initialized.add(sku)
            for w in WH:
                self.qty[w, sku] = self.opening[w, sku] + 5
        for rid, w, sku, date_, qty, price, flag in d.get("erp/goods_receipts.csv", []):
            require(w in WH and sku in src.costs and date_ == day and rid not in self.rids, rid)
            self.rids.add(rid)
            value = cents(price)
            if rid == "ERR-PZ-FLAG" or rid == "ERR-PZ-QTY":
                bad_flag = rid == "ERR-PZ-FLAG"
                require(
                    day == src.start and (qty, flag) == (("1", "invalid") if bad_flag else ("", "true")), rid
                )
                cases.hit("T-02" if bad_flag else "T-03", "erp/goods_receipts.csv", rid)
                continue
            n = int(qty)
            require(flag in ("true", "false") and n > 0 and value > 0, rid)
            if flag == "false":
                require(day == src.start, rid)
                cases.hit("RZ-09", "erp/goods_receipts.csv", rid)
            before = sum(self.qty[warehouse, sku] for warehouse in WH)
            old = self.costs.get(sku, value)
            planned = sku in self.changes[day]
            target = self.changes[day].pop(sku, old)
            require(before * old + n * value == (before + n) * target, "Średnia ważona " + rid)
            self.costs[sku] = target
            self.qty[w, sku] += n
            self.received += n
            if planned and before == 0 and sku != "SKU-A":
                require(w == WH[0], "Magazyn otwarcia")
                for dest in WH[1:]:
                    self.transfer(sku, dest, n // len(WH))
        require(not self.changes[day], "Brak przyjęcia " + day)
        for key, n in used.items():
            self.qty[key] -= n
            self.issued += n
            require(self.qty[key] >= 0, f"Ujemny bilans {key} {day}")
        if day == src.start:
            self.transfer(self.zero, WH[1], self.qty[WH[0], self.zero])
        if day > src.end:
            return
        for wh in WH:
            pending = active.copy()
            path = f"erp/stock_{wh}.csv"
            for dt, w, sku, q, res, avail, dam in d[path]:
                require(dt == day and w == wh and sku in pending, f"Klucz {dt} {w} {sku}")
                pending.remove(sku)
                q, res, avail, dam = map(int, (q, res, avail, dam))
                expected = self.qty[w, sku]
                if sku in src.bundles:
                    expected = min(self.qty[w, part] // n for part, n in src.bundles[sku])
                require(q == expected, f"Bilans {day} {wh} {sku}: {q} != {expected}")
                self.checked += 1
                if res > q:
                    require(day == src.start and res == q + 1 and dam == 0 and avail == -1, sku)
                    cases.hit("B-09", path, "|".join((dt, w, sku)))
                elif q - res - dam != avail:
                    require(
                        day == src.start and avail == q - res - dam + 1 and min(q, res, dam, avail) >= 0, sku
                    )
                    cases.hit("RZ-06", path, "|".join((dt, w, sku)))
                else:
                    require(min(q, res, avail, dam) >= 0, sku)
                if (day, w, sku) == (src.start, WH[0], self.zero):
                    require(q == 0, "Oczekiwano zera")
                    cases.stats["zero_example"] += 1
            if day == src.start and wh == WH[0]:
                require(pending == {self.absent}, "B-05")
                cases.hit("B-05", path, "|".join((day, wh, self.absent)))
            else:
                require(not pending, "Niezaplanowany brak " + day)
