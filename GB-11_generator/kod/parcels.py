"""Plan wysyłek z przekazania GB-10. Godziny skrajne pochodzą z zamówienia."""

import random
from collections import defaultdict
from decimal import Decimal

from common import WH, require

# Druga paczka wychodzi następnego dnia. Czasy pośrednie wg db/demo i t_e7_05.
# metoda w GB-10 opisuje zamówienie, a WMS podaje sposób dostawy każdej paczki.
REFERENCE = {
    "SKL-000123": (
        ("P1", "2026-10-16T12:00:00+02:00", "12.00", {1: 2}),
        ("P2", "2026-10-16T09:00:00+02:00", "10.00", {2: 1}),
    ),
    "SKL-000125": (
        ("P3", "2026-10-22T10:00:00+02:00", "12.00", {1: 1}),
        ("P4", "2026-10-22T09:00:00+02:00", "9.00", {1: 1, 2: 1}),
    ),
}


def plan(src, seed):
    route = random.Random(seed + 11)
    result = defaultdict(list)
    for day in sorted(src.dispatch):
        for i, (o, items) in enumerate(src.dispatch[day], 1):
            num = o["order_number"]
            wh = route.choice(WH)
            if o["channel_code"] != "SHOP" or num not in REFERENCE:
                result[day].append((f"P-{day}-{i}", o, items, wh))
                continue
            qty = {line: n for line, _, _, n in items}
            require(qty == {1: 2, 2: 1}, "Zmienione zamówienie referencyjne " + num)
            for j, (pid, middle, price, parts) in enumerate(REFERENCE[num]):
                parcel = dict(
                    o,
                    carrier="KURIER-" + str(j + 1),
                    cost=price,
                    split_reason="stock_split" if j else "",
                    delivery_method="parcel_locker" if j else o["delivery_method"],
                )
                parcel["shipped_at" if j else "delivered_at"] = middle
                subset = [(line, sku, offer, parts[line]) for line, sku, offer, _ in items if line in parts]
                result[parcel["shipped_at"][:10]].append((pid, parcel, subset, WH[j]))
    return result


def allocate(cents, weights):
    """Metoda największych reszt, remis wg line_no. Wszystkie kwoty w groszach."""
    total = sum(weights.values())
    require(total > 0, "Brak podstawy alokacji")
    exact = {line: Decimal(cents) * v / total for line, v in weights.items()}
    rounded = {line: int(v) for line, v in exact.items()}
    rank = sorted(weights, key=lambda k: (rounded[k] - exact[k], k))
    for k in rank[: cents - sum(rounded.values())]:
        rounded[k] += 1
    return rounded
