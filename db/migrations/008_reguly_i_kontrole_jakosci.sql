-- Etap 7 projektu bazy: reguły, których nie da się zapisać jako CHECK na jednym wierszu,
-- funkcje wspólne dla transformacji (GB-16, GB-18) i kontrole jakości z katalogu błędów (etap 5, R-07).
-- Migracja jest idempotentna: CREATE OR REPLACE, DROP TRIGGER IF EXISTS.
BEGIN;
SET LOCAL client_min_messages TO warning;

-- Dzień w czasie warszawskim (ADR-003) i klucz daty w mart (-1 = brak daty, L-02) -----------

CREATE OR REPLACE FUNCTION core.warsaw_date(p_at timestamptz) RETURNS date
LANGUAGE sql STABLE PARALLEL SAFE
RETURN (p_at AT TIME ZONE 'Europe/Warsaw')::date;

CREATE OR REPLACE FUNCTION core.date_key(p_day date) RETURNS integer
LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN coalesce(to_char(p_day, 'YYYYMMDD')::integer, -1);

-- Wersje SCD2 ważne w danym dniu (ADR-004). Transformacja woła je z dniem złożenia zamówienia. --------

CREATE OR REPLACE FUNCTION core.sku_cost_on(p_sku_id bigint, p_day date)
RETURNS TABLE (sku_cost_version_id bigint, unit_cost_pln numeric, cost_status varchar)
LANGUAGE sql STABLE
AS $$
    SELECT v.sku_cost_version_id, v.unit_cost_pln,
           (CASE WHEN v.is_complete THEN 'pełny' ELSE 'niepełny' END)::varchar
    FROM core.sku_cost_version AS v
    WHERE v.sku_id = p_sku_id AND p_day BETWEEN v.valid_from AND coalesce(v.valid_to, 'infinity')
$$;

CREATE OR REPLACE FUNCTION core.customer_segment_on(p_customer_id bigint, p_day date) RETURNS varchar
LANGUAGE sql STABLE
AS $$
    SELECT v.segment
    FROM core.customer_segment_version AS v
    WHERE v.customer_id = p_customer_id AND p_day BETWEEN v.valid_from AND coalesce(v.valid_to, 'infinity')
$$;

-- Atrybucja zamówienia (FR-14): kampania sesji ze zgodą; bez sesji albo bez zgody „nieprzypisane”,
-- sesja ze zgodą bez kampanii „brak kampanii”. Wynik to kod z mart.dim_campaign.
CREATE OR REPLACE FUNCTION core.attributed_campaign_code(p_session_id bigint) RETURNS varchar
LANGUAGE sql STABLE
AS $$
    SELECT coalesce(
        (SELECT CASE WHEN NOT s.has_consent THEN 'NIEPRZYPISANE'
                     WHEN s.campaign_id IS NULL THEN 'BRAK-KAMPANII'
                     ELSE c.campaign_code END
         FROM core.web_session AS s
         LEFT JOIN core.campaign AS c USING (campaign_id)
         WHERE s.session_id = p_session_id),
        'NIEPRZYPISANE')
$$;

-- Podział kwoty na pozycje proporcjonalnie do wag, co do grosza (FR-01 rabat koszykowy, FR-29 prowizja).
-- Grosze rozdzielamy metodą największych reszt, przy remisie wygrywa niższy numer pozycji.
-- Gdy suma wag wynosi 0, zwracamy NULL: kwota zostaje na zamówieniu jako nieprzypisana.
CREATE OR REPLACE FUNCTION core.allocate_amount(p_total numeric, p_weights numeric[]) RETURNS numeric[]
LANGUAGE sql IMMUTABLE
AS $$
    WITH w AS (
        SELECT i, weight
        FROM unnest(p_weights) WITH ORDINALITY AS u(weight, i)
    ), s AS (
        SELECT sum(weight) AS total_weight FROM w
    ), base AS (
        SELECT w.i,
               p_total * 100 * w.weight / s.total_weight AS exact_cents,
               floor(p_total * 100 * w.weight / s.total_weight) AS floor_cents
        FROM w, s
        WHERE s.total_weight > 0
    ), ranked AS (
        SELECT i, floor_cents,
               row_number() OVER (ORDER BY exact_cents - floor_cents DESC, i) AS rnk,
               round(p_total * 100) - sum(floor_cents) OVER () AS left_cents
        FROM base
    )
    SELECT array_agg((floor_cents + CASE WHEN rnk <= left_cents THEN 1 ELSE 0 END) / 100.0 ORDER BY i)::numeric[]
    FROM ranked
$$;

-- B-04: suma ilości we wszystkich paczkach nie może przekroczyć ilości w pozycji ---------------------
-- Reguła obejmuje kilka wierszy shipment_line, dlatego jest wyzwalaczem, a nie ograniczeniem CHECK.
-- Blokada wiersza pozycji (FOR UPDATE) sprawia, że dwie równoległe transakcje nie przekroczą limitu razem.
CREATE OR REPLACE FUNCTION core.check_shipment_line_quantity() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_ordered  integer;
    v_shipped  integer;
BEGIN
    SELECT quantity INTO v_ordered
    FROM core.sales_order_line
    WHERE order_line_id = NEW.order_line_id
    FOR UPDATE;

    SELECT coalesce(sum(quantity), 0) INTO v_shipped
    FROM core.shipment_line
    WHERE order_line_id = NEW.order_line_id
      -- Nie liczymy wiersza o tym samym kluczu: przy UPDATE to jego stara wersja, a przy INSERT
      -- powtórka z powtórnego importu, którą i tak zatrzyma klucz główny albo ON CONFLICT.
      -- Wyzwalacz BEFORE działa przed sprawdzeniem konfliktu, więc bez tego powtórny import by się nie udał.
      AND shipment_id <> NEW.shipment_id
      AND NOT (TG_OP = 'UPDATE' AND shipment_id = OLD.shipment_id AND order_line_id = OLD.order_line_id);

    IF v_shipped + NEW.quantity > v_ordered THEN
        RAISE EXCEPTION 'B-04: w paczkach % szt., a w pozycji % szt. (order_line_id %)',
                        v_shipped + NEW.quantity, v_ordered, NEW.order_line_id
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS shipment_line_quantity_b04 ON core.shipment_line;
CREATE TRIGGER shipment_line_quantity_b04
    BEFORE INSERT OR UPDATE OF quantity, order_line_id ON core.shipment_line
    FOR EACH ROW EXECUTE FUNCTION core.check_shipment_line_quantity();

-- Kontrole jakości (R-07: co najmniej 10). Każda zwraca liczbę naruszeń i przykładowy klucz.
-- Kody B-xx pochodzą z katalogu błędów (etap 5), kody J-xx to kontrole spójności core i mart.
-- Transformacja uruchamia je po każdym przebiegu; dobry przebieg ma same zera.
CREATE OR REPLACE FUNCTION core.quality_check()
RETURNS TABLE (rule_code varchar, rule_name text, violations bigint, example text)
LANGUAGE sql STABLE
AS $$
    -- B-03: zwrot większy niż sprzedaż
    SELECT 'B-03'::varchar, 'zwrot (odstąpienie) większy niż sprzedana ilość', count(*), min(x.order_line_id)::text
    FROM (SELECT l.order_line_id
          FROM core.rma_line AS r
          JOIN core.rma_case AS c USING (rma_case_id)
          JOIN core.sales_order_line AS l USING (order_line_id)
          WHERE c.case_type = 'withdrawal'
          GROUP BY l.order_line_id, l.quantity
          HAVING sum(r.quantity) > l.quantity) AS x
    UNION ALL
    -- B-04: paczki większe niż pozycja (na wypadek danych sprzed wyzwalacza)
    SELECT 'B-04', 'suma ilości w paczkach większa niż ilość w pozycji', count(*), min(x.order_line_id)::text
    FROM (SELECT l.order_line_id
          FROM core.shipment_line AS s
          JOIN core.sales_order_line AS l USING (order_line_id)
          GROUP BY l.order_line_id, l.quantity
          HAVING sum(s.quantity) > l.quantity) AS x
    UNION ALL
    -- B-07: pozycja zamówienia wymiany bez pozycji pierwotnej
    SELECT 'B-07', 'pozycja zamówienia wymiany bez pozycji pierwotnej', count(*), min(l.order_line_id)::text
    FROM core.sales_order_line AS l
    JOIN core.sales_order AS o USING (order_id)
    WHERE o.order_type = 'exchange' AND l.original_order_line_id IS NULL
    UNION ALL
    -- B-08: nadanie przed złożeniem zamówienia (doręczenie przed nadaniem blokuje CHECK w core.shipment)
    SELECT 'B-08', 'nadanie paczki przed złożeniem zamówienia', count(*), min(s.source_shipment_id)
    FROM core.shipment AS s
    JOIN core.sales_order AS o USING (order_id)
    WHERE s.shipped_at < o.ordered_at
    UNION ALL
    -- J-01: dzień sprzedaży to pierwsza potwierdzona płatność (ADR-003)
    SELECT 'J-01', 'paid_at różne od najwcześniejszej płatności (ADR-003)', count(*), min(o.order_number)
    FROM core.sales_order AS o
    LEFT JOIN (SELECT order_id, min(confirmed_at) AS first_paid FROM core.sales_payment GROUP BY order_id) AS p
           USING (order_id)
    WHERE o.paid_at IS DISTINCT FROM p.first_paid
    UNION ALL
    -- J-02: przydział rabatu koszykowego sumuje się do rabatu zamówienia (FR-01)
    SELECT 'J-02', 'suma przydziału rabatu koszykowego różna od rabatu zamówienia (FR-01)', count(*), min(x.order_number)
    FROM (SELECT o.order_number
          FROM core.sales_order AS o
          JOIN core.sales_order_line AS l USING (order_id)
          GROUP BY o.order_id, o.order_number, o.basket_discount_pln
          HAVING sum(l.basket_discount_alloc_pln) <> o.basket_discount_pln) AS x
    UNION ALL
    -- J-03: prowizja pozycji i nieprzypisana równa prowizji zamówienia ze źródła, co do grosza (FR-29)
    SELECT 'J-03', 'prowizja pozycji + nieprzypisana różna od prowizji ze źródła (FR-29)', count(*), min(x.order_number)
    FROM (SELECT o.order_number
          FROM core.sales_order AS o
          JOIN core.sales_order_line AS l USING (order_id)
          WHERE o.source_commission_pln IS NOT NULL
          GROUP BY o.order_id, o.order_number, o.source_commission_pln, o.unassigned_commission_pln
          HAVING coalesce(sum(l.commission_pln), 0) + o.unassigned_commission_pln <> o.source_commission_pln) AS x
    UNION ALL
    -- J-04: koszt pozycji z wersji ważnej w dniu złożenia, status zgodny z pełnością kosztu (ADR-004, FR-04)
    SELECT 'J-04', 'koszt pozycji inny niż wersja z dnia złożenia albo zły status kosztu (ADR-004, FR-04)',
           count(*), min(l.order_line_id)::text
    FROM core.sales_order_line AS l
    JOIN core.sales_order AS o USING (order_id)
    LEFT JOIN LATERAL core.sku_cost_on(l.sku_id, core.warsaw_date(o.ordered_at)) AS v ON true
    WHERE l.unit_cost_pln IS DISTINCT FROM v.unit_cost_pln
       OR l.cost_status <> coalesce(v.cost_status, 'brak')
    UNION ALL
    -- J-05: dni sprzedaży i złożenia w mart zgodne z core, w czasie warszawskim (ADR-003)
    SELECT 'J-05', 'dzień sprzedaży albo złożenia w mart inny niż w core (ADR-003)', count(*), min(o.order_number)
    FROM core.sales_order AS o
    JOIN mart.fact_order AS f USING (order_id)
    WHERE f.order_date_key <> core.date_key(core.warsaw_date(o.ordered_at))
       OR f.sale_date_key <> core.date_key(core.warsaw_date(o.paid_at))
       OR EXISTS (SELECT 1 FROM mart.fact_sales_line AS s
                  WHERE s.order_id = o.order_id
                    AND (s.order_date_key <> f.order_date_key OR s.sale_date_key <> f.sale_date_key))
    UNION ALL
    -- J-06: wersja produktu i klienta w fakcie sprzedaży ważna w dniu złożenia (ADR-004, granica SCD2)
    SELECT 'J-06', 'wersja produktu albo klienta w fact_sales_line nieważna w dniu złożenia (ADR-004)',
           count(*), min(f.order_line_id)::text
    FROM mart.fact_sales_line AS f
    JOIN core.sales_order_line AS l USING (order_line_id)
    JOIN core.sales_order AS o ON o.order_id = l.order_id
    JOIN mart.dim_product AS p ON p.product_key = f.product_key
    JOIN mart.dim_customer AS c ON c.customer_key = f.customer_key
    WHERE p.sku_id <> l.sku_id
       OR NOT (core.warsaw_date(o.ordered_at) BETWEEN p.valid_from AND coalesce(p.valid_to, 'infinity'))
       OR c.customer_id <> coalesce(o.customer_id, -1)
       OR (c.customer_key <> -1
           AND NOT (core.warsaw_date(o.ordered_at) BETWEEN c.valid_from AND coalesce(c.valid_to, 'infinity')))
    UNION ALL
    -- J-07: atrybucja tylko z jednoznacznej sesji ze zgodą (FR-14, NFR-05)
    SELECT 'J-07', 'kampania albo sesja zamówienia niezgodna z regułą atrybucji (FR-14)', count(*), min(f.order_number)
    FROM mart.fact_order AS f
    JOIN core.sales_order AS o USING (order_id)
    JOIN mart.dim_campaign AS d ON d.campaign_key = f.campaign_key
    LEFT JOIN core.web_session AS s ON s.session_id = o.session_id
    WHERE d.campaign_code <> core.attributed_campaign_code(o.session_id)
       OR f.session_id IS DISTINCT FROM (CASE WHEN s.has_consent THEN s.session_id END)
       OR EXISTS (SELECT 1 FROM mart.fact_sales_line AS l
                  WHERE l.order_id = f.order_id AND l.campaign_key <> f.campaign_key)
    UNION ALL
    -- J-08: sprzedaż opłacona w core i w mart: ta sama liczba pozycji i suma co do grosza (NFR-02)
    SELECT 'J-08', 'liczba albo suma opłaconych pozycji sprzedaży w mart różna od core (NFR-02)',
           CASE WHEN c.n = m.n AND c.v = m.v THEN 0 ELSE 1 END,
           format('core %s poz. / %s zł, mart %s poz. / %s zł', c.n, c.v, m.n, m.v)
    FROM (SELECT count(*) AS n, coalesce(sum(l.line_net_pln), 0) AS v
          FROM core.sales_order_line AS l
          JOIN core.sales_order AS o USING (order_id)
          WHERE o.order_type = 'sale' AND o.paid_at IS NOT NULL) AS c,
         (SELECT count(*) AS n, coalesce(sum(line_net_pln), 0) AS v FROM mart.fact_sales_line) AS m
    UNION ALL
    -- J-09: każde złożone zamówienie jest w fact_order i nic ponad to (FR-12)
    SELECT 'J-09', 'zamówienie z core bez wiersza w fact_order albo odwrotnie (FR-12)', count(*),
           min(coalesce(o.order_number, f.order_number))
    FROM core.sales_order AS o
    FULL JOIN mart.fact_order AS f USING (order_id)
    WHERE o.order_id IS NULL OR f.order_id IS NULL
    UNION ALL
    -- J-10: koszt paczek przypisany do pozycji sumuje się do kosztu paczek zamówienia (FR-20, FR-29)
    SELECT 'J-10', 'suma kosztu paczek na pozycjach różna od kosztu paczek zamówienia (FR-29)', count(*),
           min(x.order_number)
    FROM (SELECT o.order_number
          FROM core.sales_order AS o
          JOIN (SELECT order_id, sum(shipment_cost_pln) AS cost
                FROM core.shipment
                GROUP BY order_id
                HAVING count(*) = count(shipment_cost_pln)) AS s USING (order_id)
          JOIN (SELECT order_id, sum(shipment_cost_pln) AS cost
                FROM mart.fact_sales_line
                GROUP BY order_id) AS f USING (order_id)
          WHERE f.cost IS DISTINCT FROM s.cost) AS x
$$;

-- Uprawnienia: funkcje core są dla transformacji (ADR-002) ---------------------------------------

REVOKE ALL ON FUNCTION core.warsaw_date(timestamptz), core.date_key(date), core.sku_cost_on(bigint, date),
                       core.customer_segment_on(bigint, date), core.attributed_campaign_code(bigint),
                       core.allocate_amount(numeric, numeric[]), core.check_shipment_line_quantity(),
                       core.quality_check()
    FROM public;
GRANT EXECUTE ON FUNCTION core.warsaw_date(timestamptz), core.date_key(date), core.sku_cost_on(bigint, date),
                          core.customer_segment_on(bigint, date), core.attributed_campaign_code(bigint),
                          core.allocate_amount(numeric, numeric[]), core.check_shipment_line_quantity(),
                          core.quality_check()
    TO gb_transform;

-- Opisy (NFR-12) ----------------------------------------------------------------------------------

COMMENT ON FUNCTION core.warsaw_date(timestamptz) IS 'Dzień w czasie Europe/Warsaw; dzień sprzedaży i złożenia liczymy tylko tą funkcją (ADR-003)';
COMMENT ON FUNCTION core.date_key(date) IS 'Klucz daty mart w formacie RRRRMMDD; brak daty daje -1 (L-02, F-12)';
COMMENT ON FUNCTION core.sku_cost_on(
    bigint, date
) IS 'Wersja kosztu SKU ważna w danym dniu i status kosztu: pełny albo niepełny; brak wiersza = brak kosztu (ADR-004, FR-04)';
COMMENT ON FUNCTION core.customer_segment_on(bigint, date) IS 'Segment klienta (B2C albo B2B) ważny w danym dniu (ADR-004)';
COMMENT ON FUNCTION core.attributed_campaign_code(
    bigint
) IS 'Kod kampanii z mart.dim_campaign dla sesji zamówienia: kampania sesji ze zgodą, BRAK-KAMPANII albo NIEPRZYPISANE (FR-14)';
COMMENT ON FUNCTION core.allocate_amount(
    numeric, numeric[]
) IS 'Podział kwoty proporcjonalnie do wag co do grosza, metodą największych reszt; remis wygrywa niższy numer; suma wag 0 daje NULL (FR-01, FR-29)';
COMMENT ON FUNCTION core.check_shipment_line_quantity() IS 'Wyzwalacz B-04: suma ilości w paczkach nie większa niż ilość w pozycji zamówienia';
COMMENT ON FUNCTION core.quality_check() IS 'Kontrole jakości B-03, B-04, B-07, B-08 i J-01–J-10; poprawny przebieg ma same zera (R-07, NFR-02)';

COMMIT;
