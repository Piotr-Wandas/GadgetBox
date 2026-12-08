BEGIN;
SET LOCAL client_min_messages TO WARNING;

-- Model startowy z GB-06. Strefy zgodne z GB-13: staging, core, mart.
-- Rejestr przebiegów i odrzuceń trafi do staging w GB-13 (bez osobnego schematu audit).
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;

CREATE TABLE IF NOT EXISTS core.channel (
    channel_code text PRIMARY KEY,
    channel_name text NOT NULL
);

CREATE TABLE IF NOT EXISTS core.product_variant (
    sku text PRIMARY KEY,
    product_name text NOT NULL,
    brand text NOT NULL,
    category text NOT NULL
);

CREATE TABLE IF NOT EXISTS core.sales_order (
    order_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    channel_code text NOT NULL REFERENCES core.channel(channel_code),
    order_number text NOT NULL,
    ordered_at timestamptz NOT NULL,
    paid_at timestamptz,
    order_status text NOT NULL CHECK (order_status IN ('placed', 'paid', 'shipped', 'delivered', 'cancelled')),
    UNIQUE (channel_code, order_number),
    CHECK (paid_at IS NULL OR paid_at >= ordered_at)
);

CREATE TABLE IF NOT EXISTS core.sales_order_line (
    order_line_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id bigint NOT NULL REFERENCES core.sales_order(order_id),
    line_no integer NOT NULL CHECK (line_no > 0),
    sku text NOT NULL REFERENCES core.product_variant(sku),
    quantity integer NOT NULL CHECK (quantity > 0),
    line_net_pln numeric(14, 2) NOT NULL CHECK (line_net_pln >= 0),
    UNIQUE (order_id, line_no)
);

CREATE TABLE IF NOT EXISTS core.rma_case (
    case_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_system text NOT NULL,
    case_number text NOT NULL,
    case_type text NOT NULL CHECK (case_type IN ('withdrawal', 'complaint')),
    opened_at timestamptz NOT NULL,
    UNIQUE (source_system, case_number)
);

CREATE TABLE IF NOT EXISTS core.rma_case_line (
    case_id bigint NOT NULL REFERENCES core.rma_case(case_id),
    line_no integer NOT NULL CHECK (line_no > 0),
    order_line_id bigint NOT NULL REFERENCES core.sales_order_line(order_line_id),
    unit_ref text,
    quantity integer NOT NULL CHECK (quantity > 0),
    outcome text NOT NULL CHECK (outcome IN ('pending', 'accepted', 'rejected', 'withdrawn')),
    received_at timestamptz,
    PRIMARY KEY (case_id, line_no),
    CHECK (unit_ref IS NULL OR (length(btrim(unit_ref)) > 0 AND quantity = 1))
);

CREATE INDEX IF NOT EXISTS rma_order_line_idx ON core.rma_case_line(order_line_id);

CREATE OR REPLACE VIEW mart.v_sales_line AS
SELECT line.order_line_id, orders.order_id, orders.order_number, orders.channel_code,
       (orders.ordered_at AT TIME ZONE 'Europe/Warsaw')::date AS sale_date,
       line.sku, product.product_name, product.brand, product.category,
       line.quantity, line.line_net_pln
FROM core.sales_order_line AS line
JOIN core.sales_order AS orders USING (order_id)
JOIN core.product_variant AS product USING (sku)
WHERE orders.paid_at IS NOT NULL AND orders.order_status <> 'cancelled';

CREATE OR REPLACE VIEW mart.v_rma_line AS
SELECT rma.case_id, rma.case_number, rma.case_type,
       line.line_no, line.order_line_id, line.unit_ref, line.quantity, line.outcome,
       (rma.opened_at AT TIME ZONE 'Europe/Warsaw')::date AS opened_on,
       (line.received_at AT TIME ZONE 'Europe/Warsaw')::date AS received_on,
       sales.order_id, sales.order_number, sales.channel_code, sales.sale_date, sales.sku
FROM core.rma_case_line AS line
JOIN core.rma_case AS rma USING (case_id)
JOIN mart.v_sales_line AS sales USING (order_line_id);

COMMENT ON COLUMN core.sales_order_line.line_net_pln IS 'Całkowita wartość pozycji po rabatach, bez VAT i dostawy';
COMMENT ON COLUMN core.rma_case_line.unit_ref IS 'Identyfikator egzemplarza potwierdzony w źródle, porównywalny w ramach pozycji zamówienia';
COMMENT ON VIEW mart.v_sales_line IS 'Jeden wiersz na kwalifikującą się pozycję zamówienia';
COMMENT ON VIEW mart.v_rma_line IS 'Jeden wiersz na pozycję sprawy, powiązany z kwalifikującą się pozycją sprzedaży';

COMMIT;
