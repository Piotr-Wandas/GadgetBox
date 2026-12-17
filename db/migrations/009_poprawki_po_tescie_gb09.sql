-- Poprawki po teście GB-09 (strona „Tesy ERD, ziarna i kontrakty danych”, 15.12.2026):
--   B-16   paczka, sprawa RMA i korekta muszą dotyczyć pozycji tego samego zamówienia (DEF-01)
--   FR-08  dzień korekty sprzedaży to dzień decyzji (decided_on), a nie weryfikacji (DEF-03)
--   EAN    tylko z poprawną cyfrą kontrolną (OB-01)
--   B-03   zwrot odrzucony nie liczy się do limitu sprzedanych sztuk (OB-02)
--   status bieżący przy dwóch zmianach statusu w tej samej chwili (OB-05)
--   J-12   jedna migawka zapasu SKU w magazynie na dzień, z wersji produktu ważnej w tym dniu (TC-46)
-- Kontrole jakości (core.quality_check) przenieśliśmy tu z 008, bo korzystają z nowej kolumny decided_on.
-- Migracja jest idempotentna: ADD COLUMN IF NOT EXISTS, CREATE OR REPLACE, DROP TRIGGER IF EXISTS.
BEGIN;
SET LOCAL client_min_messages TO warning;

-- Dzień decyzji w sprawie RMA (DEF-03) ----------------------------------------------------------
-- Kontrakt (etap 5) mapuje decided_on z rma/case_lines.csv na dzień korekty. Wcześniej core nie miał tej daty,
-- więc korektę dało się wyliczyć tylko z verified_on, a weryfikacja i decyzja mogą wypaść w różnych miesiącach.

ALTER TABLE core.rma_line ADD COLUMN IF NOT EXISTS decided_on date;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'rma_line_decided_on_check') THEN
        ALTER TABLE core.rma_line ADD CONSTRAINT rma_line_decided_on_check
            CHECK (decided_on IS NULL OR (decided_on >= reported_on AND resolution_code IS NOT NULL));
    END IF;
END $$;

-- Baza sprzed tej migracji ma korekty bez daty decyzji. Korekta była księgowana w dniu decyzji (kontrakt etapu 5),
-- więc dla pozycji, z której powstała korekta, przyjmujemy decided_on = approved_on. Pozycje bez korekty zostają puste.
UPDATE core.rma_line AS r
SET decided_on = c.approved_on
FROM core.sales_correction AS c
WHERE c.rma_line_id = r.rma_line_id
  AND r.decided_on IS NULL
  AND r.resolution_code IS NOT NULL
  AND c.approved_on >= r.reported_on;

-- EAN z cyfrą kontrolną (OB-01) ------------------------------------------------------------------
-- Kontrakt wymaga 13 cyfr z poprawną cyfrą kontrolną; 004 sprawdzał tylko długość.

CREATE OR REPLACE FUNCTION core.ean13_is_valid(p_code text) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE
AS $$
    SELECT CASE
        WHEN p_code IS NULL OR p_code !~ '^[0-9]{13}$' THEN false
        ELSE (10 - (SELECT sum(substr(p_code, i, 1)::integer * CASE WHEN i % 2 = 0 THEN 3 ELSE 1 END)
                    FROM generate_series(1, 12) AS i) % 10) % 10 = substr(p_code, 13, 1)::integer
    END
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sku_alias_ean_check_digit') THEN
        ALTER TABLE core.sku_alias ADD CONSTRAINT sku_alias_ean_check_digit
            CHECK (alias_type <> 'ean' OR core.ean13_is_valid(alias_code));
    END IF;
END $$;

-- B-16: paczka i sprawa RMA dotyczą pozycji swojego zamówienia (DEF-01) -------------------------
-- Klucze obce sprawdzają tylko, czy pozycja istnieje. Paczka zamówienia Z1 mogła więc wskazać pozycję Z2,
-- a B-04 sprawdza tylko ilość. Brak rekordu nadrzędnego zostawiamy kluczom obcym (błąd 23503).

CREATE OR REPLACE FUNCTION core.check_line_same_order() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_line_order    bigint;
    v_parent_order  bigint;
    v_parent        text;
BEGIN
    SELECT order_id INTO v_line_order FROM core.sales_order_line WHERE order_line_id = NEW.order_line_id;
    IF TG_TABLE_NAME = 'shipment_line' THEN
        SELECT order_id INTO v_parent_order FROM core.shipment WHERE shipment_id = NEW.shipment_id;
        v_parent := format('paczka %s', NEW.shipment_id);
    ELSE
        SELECT order_id INTO v_parent_order FROM core.rma_case WHERE rma_case_id = NEW.rma_case_id;
        v_parent := format('sprawa RMA %s', NEW.rma_case_id);
    END IF;

    IF v_line_order <> v_parent_order THEN
        RAISE EXCEPTION 'B-16: % należy do zamówienia %, a pozycja % do zamówienia %',
                        v_parent, v_parent_order, NEW.order_line_id, v_line_order
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS shipment_line_same_order_b16 ON core.shipment_line;
CREATE TRIGGER shipment_line_same_order_b16
    BEFORE INSERT OR UPDATE OF shipment_id, order_line_id ON core.shipment_line
    FOR EACH ROW EXECUTE FUNCTION core.check_line_same_order();

DROP TRIGGER IF EXISTS rma_line_same_order_b16 ON core.rma_line;
CREATE TRIGGER rma_line_same_order_b16
    BEFORE INSERT OR UPDATE OF rma_case_id, order_line_id ON core.rma_line
    FOR EACH ROW EXECUTE FUNCTION core.check_line_same_order();

-- Zmiana zamówienia w paczce albo sprawie nie może zostawić pozycji z innego zamówienia.
CREATE OR REPLACE FUNCTION core.check_order_change_keeps_lines() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_line  bigint;
BEGIN
    IF TG_TABLE_NAME = 'shipment' THEN
        SELECT sl.order_line_id INTO v_line
        FROM core.shipment_line AS sl JOIN core.sales_order_line AS l USING (order_line_id)
        WHERE sl.shipment_id = NEW.shipment_id AND l.order_id <> NEW.order_id
        LIMIT 1;
    ELSE
        SELECT r.order_line_id INTO v_line
        FROM core.rma_line AS r JOIN core.sales_order_line AS l USING (order_line_id)
        WHERE r.rma_case_id = NEW.rma_case_id AND l.order_id <> NEW.order_id
        LIMIT 1;
    END IF;
    IF v_line IS NOT NULL THEN
        RAISE EXCEPTION 'B-16: po zmianie zamówienia na % % zawiera pozycję % innego zamówienia',
                        NEW.order_id, TG_TABLE_NAME, v_line
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS shipment_order_change_b16 ON core.shipment;
CREATE TRIGGER shipment_order_change_b16
    BEFORE UPDATE OF order_id ON core.shipment
    FOR EACH ROW EXECUTE FUNCTION core.check_order_change_keeps_lines();

DROP TRIGGER IF EXISTS rma_case_order_change_b16 ON core.rma_case;
CREATE TRIGGER rma_case_order_change_b16
    BEFORE UPDATE OF order_id ON core.rma_case
    FOR EACH ROW EXECUTE FUNCTION core.check_order_change_keeps_lines();

-- Korekta sprzedaży: ta sama pozycja co w sprawie i dzień decyzji (B-16, FR-08) ---------------------

CREATE OR REPLACE FUNCTION core.check_sales_correction() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_line     bigint;
    v_decided  date;
BEGIN
    SELECT order_line_id, decided_on INTO v_line, v_decided
    FROM core.rma_line WHERE rma_line_id = NEW.rma_line_id;
    IF NOT FOUND THEN
        RETURN NEW;
    END IF;

    IF v_line <> NEW.order_line_id THEN
        RAISE EXCEPTION 'B-16: korekta dotyczy pozycji %, a pozycja sprawy RMA to %', NEW.order_line_id, v_line
              USING ERRCODE = 'check_violation';
    END IF;
    IF v_decided IS NULL THEN
        RAISE EXCEPTION 'FR-08: korekta do pozycji sprawy % bez decyzji (decided_on)', NEW.rma_line_id
              USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.approved_on <> v_decided THEN
        RAISE EXCEPTION 'FR-08: korekta z dniem %, a decyzja w sprawie zapadła %', NEW.approved_on, v_decided
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS sales_correction_rma_fr08 ON core.sales_correction;
CREATE TRIGGER sales_correction_rma_fr08
    BEFORE INSERT OR UPDATE OF order_line_id, rma_line_id, approved_on ON core.sales_correction
    FOR EACH ROW EXECUTE FUNCTION core.check_sales_correction();

-- Status bieżący zamówienia (K-06, OB-05) ------------------------------------------------------
-- Status bieżący to ostatnia zmiana. Gdy dwie zmiany mają ten sam changed_at, wygrywa status
-- dalszy w cyklu życia: placed, paid, shipped, delivered, a anulowanie jest zawsze końcem.

CREATE OR REPLACE FUNCTION core.order_status_rank(p_status varchar) RETURNS integer
LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN array_position(ARRAY['placed', 'paid', 'shipped', 'delivered', 'cancelled']::varchar[], p_status);

CREATE OR REPLACE FUNCTION core.current_order_status(p_order_id bigint) RETURNS varchar
LANGUAGE sql STABLE
AS $$
    SELECT status_code
    FROM core.sales_order_status
    WHERE order_id = p_order_id
    ORDER BY changed_at DESC, core.order_status_rank(status_code) DESC
    LIMIT 1
$$;

-- Kontrole jakości (R-07: co najmniej 10, mamy 18). Każda zwraca liczbę naruszeń i przykładowy klucz.
-- Kody B-xx pochodzą z katalogu błędów (etap 5), kody J-xx to kontrole spójności core i mart.
-- Transformacja uruchamia je po każdym przebiegu; dobry przebieg ma same zera.
CREATE OR REPLACE FUNCTION core.quality_check()
RETURNS TABLE (rule_code varchar, rule_name text, violations bigint, example text)
LANGUAGE sql STABLE
AS $$
    -- B-03: zwrot większy niż sprzedaż. Zwrot odrzucony nie zabiera sztuki, a sprawa w toku tak (OB-02).
    SELECT 'B-03'::varchar, 'zwrot (odstąpienie) większy niż sprzedana ilość', count(*), min(x.order_line_id)::text
    FROM (SELECT l.order_line_id
          FROM core.rma_line AS r
          JOIN core.rma_case AS c USING (rma_case_id)
          JOIN core.sales_order_line AS l USING (order_line_id)
          WHERE c.case_type = 'withdrawal' AND r.resolution_code IS DISTINCT FROM 'rejected'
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
    -- B-16: paczka, sprawa RMA albo korekta wskazuje pozycję innego zamówienia (na wypadek danych sprzed wyzwalacza)
    SELECT 'B-16', 'paczka, sprawa RMA albo korekta z pozycją innego zamówienia', count(*), min(x.order_line_id)::text
    FROM (SELECT sl.order_line_id
          FROM core.shipment_line AS sl
          JOIN core.shipment AS s USING (shipment_id)
          JOIN core.sales_order_line AS l USING (order_line_id)
          WHERE s.order_id <> l.order_id
          UNION ALL
          SELECT r.order_line_id
          FROM core.rma_line AS r
          JOIN core.rma_case AS c USING (rma_case_id)
          JOIN core.sales_order_line AS l USING (order_line_id)
          WHERE c.order_id <> l.order_id
          UNION ALL
          SELECT k.order_line_id
          FROM core.sales_correction AS k
          JOIN core.rma_line AS r USING (rma_line_id)
          WHERE k.order_line_id <> r.order_line_id) AS x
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
    UNION ALL
    -- J-11: korekta sprzedaży w dniu decyzji w sprawie RMA (FR-08, DEF-03)
    SELECT 'J-11', 'korekta sprzedaży bez decyzji albo z dniem innym niż decyzja w sprawie (FR-08)', count(*),
           min(k.correction_id)::text
    FROM core.sales_correction AS k
    JOIN core.rma_line AS r USING (rma_line_id)
    WHERE k.approved_on IS DISTINCT FROM r.decided_on
    UNION ALL
    -- J-12: jedna migawka SKU w magazynie na dzień, z wersji produktu ważnej w tym dniu (ziarno migawki, TC-46)
    SELECT 'J-12', 'migawka zapasu z wersją produktu nieważną w tym dniu albo dwie migawki jednego SKU', count(*),
           min(x.date_key)::text
    FROM (SELECT f.date_key, f.warehouse_key, p.sku_id
          FROM mart.fact_stock_daily AS f
          JOIN mart.dim_date AS d USING (date_key)
          JOIN mart.dim_product AS p USING (product_key)
          WHERE NOT (d.date_day BETWEEN p.valid_from AND coalesce(p.valid_to, 'infinity'))
          UNION
          SELECT f.date_key, f.warehouse_key, p.sku_id
          FROM mart.fact_stock_daily AS f
          JOIN mart.dim_product AS p USING (product_key)
          GROUP BY f.date_key, f.warehouse_key, p.sku_id
          HAVING count(*) > 1) AS x
    UNION ALL
    -- J-13: status bieżący zgodny z historią statusów, także przy remisie czasu (K-06, OB-05)
    SELECT 'J-13', 'status bieżący zamówienia inny niż ostatnia zmiana w historii (K-06)', count(*), min(o.order_number)
    FROM core.sales_order AS o
    WHERE EXISTS (SELECT 1 FROM core.sales_order_status AS s WHERE s.order_id = o.order_id)
      AND o.current_status <> core.current_order_status(o.order_id)
$$;

-- Uprawnienia: funkcje core są dla transformacji (ADR-002) ---------------------------------------

REVOKE ALL ON FUNCTION core.ean13_is_valid(text), core.check_line_same_order(), core.check_order_change_keeps_lines(),
                       core.check_sales_correction(), core.order_status_rank(varchar),
                       core.current_order_status(bigint), core.quality_check()
    FROM public;
GRANT EXECUTE ON FUNCTION core.ean13_is_valid(text), core.check_line_same_order(), core.check_order_change_keeps_lines(),
                          core.check_sales_correction(), core.order_status_rank(varchar),
                          core.current_order_status(bigint), core.quality_check()
    TO gb_transform;

-- Opisy (NFR-12) ----------------------------------------------------------------------------------

COMMENT ON COLUMN core.rma_line.decided_on IS 'Dzień zatwierdzenia rozstrzygnięcia; to dzień korekty sprzedaży (FR-08)';
COMMENT ON FUNCTION core.ean13_is_valid(text) IS 'Czy kod to EAN-13 z poprawną cyfrą kontrolną (kontrakt etapu 5, typ ean)';
COMMENT ON FUNCTION core.check_line_same_order() IS 'Wyzwalacz B-16: paczka i sprawa RMA wskazują tylko pozycje swojego zamówienia';
COMMENT ON FUNCTION core.check_order_change_keeps_lines() IS
    'Wyzwalacz B-16: zmiana zamówienia w paczce albo sprawie RMA nie zostawia pozycji innego zamówienia';
COMMENT ON FUNCTION core.check_sales_correction() IS 'Wyzwalacz B-16 i FR-08: korekta dotyczy pozycji sprawy RMA i ma dzień decyzji (decided_on)';
COMMENT ON FUNCTION core.order_status_rank(varchar) IS 'Kolejność statusu w cyklu życia zamówienia; rozstrzyga remis czasu zmian (K-06)';
COMMENT ON FUNCTION core.current_order_status(bigint) IS 'Status bieżący: ostatnia zmiana, a przy tym samym changed_at status dalszy w cyklu życia (K-06)';
COMMENT ON FUNCTION core.quality_check() IS 'Kontrole jakości B-03, B-04, B-07, B-08, B-16 i J-01–J-13; poprawny przebieg ma same zera (R-07, NFR-02)';

COMMIT;
