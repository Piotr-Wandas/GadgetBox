-- Etap 7 projektu bazy: reguły, których nie da się zapisać jako CHECK na jednym wierszu,
-- i funkcje wspólne dla transformacji (GB-16, GB-18). Kontrole jakości (core.quality_check) są w 009.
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

-- Uprawnienia: funkcje core są dla transformacji (ADR-002) ---------------------------------------

REVOKE ALL ON FUNCTION core.warsaw_date(timestamptz), core.date_key(date), core.sku_cost_on(bigint, date),
                       core.customer_segment_on(bigint, date), core.attributed_campaign_code(bigint),
                       core.allocate_amount(numeric, numeric[]), core.check_shipment_line_quantity()
    FROM public;
GRANT EXECUTE ON FUNCTION core.warsaw_date(timestamptz), core.date_key(date), core.sku_cost_on(bigint, date),
                          core.customer_segment_on(bigint, date), core.attributed_campaign_code(bigint),
                          core.allocate_amount(numeric, numeric[]), core.check_shipment_line_quantity()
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

COMMIT;
