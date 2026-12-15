-- Etap 6 projektu bazy (GB-13): tabele staging 1:1 z plikami kontraktów (etap 5).
-- Każdy plik ma tabelę staging.<źródło>_<plik>. Kolumny źródłowe są tekstowe: typy sprawdza import (T-02),
-- a do staging trafiają tylko wiersze bez błędów technicznych (ADR-005).
-- Kolumny z danymi osobowymi mają komentarz DANE OSOBOWE i nie przechodzą do core (ADR-006).
BEGIN;
SET LOCAL client_min_messages TO warning;

CREATE TABLE IF NOT EXISTS staging.shop_orders (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    order_type text,
    rma_case_number text,
    customer_ref text,
    guest_email text,
    ordered_at text,
    basket_discount_pln text,
    shipping_fee_pln text,
    order_net_pln text,
    delivery_name text,
    delivery_phone text,
    delivery_street text,
    delivery_city text,
    delivery_postal_code text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_orders IS 'Jeden wiersz to wiersz pliku shop/orders.csv (kontrakt, etap 5)';
COMMENT ON COLUMN staging.shop_orders.guest_email IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_orders.delivery_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_orders.delivery_phone IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_orders.delivery_street IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';

CREATE TABLE IF NOT EXISTS staging.shop_order_lines (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    line_no text,
    offer_code text,
    quantity text,
    unit_price_net_pln text,
    product_discount_pln text,
    promotion_code text,
    original_order_number text,
    original_line_no text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_order_lines IS 'Jeden wiersz to wiersz pliku shop/order_lines.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.shop_payments (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    payment_id text,
    order_number text,
    confirmed_at text,
    amount_gross_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_payments IS 'Jeden wiersz to wiersz pliku shop/payments.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.shop_order_status_history (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    status_code text,
    changed_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_order_status_history IS 'Jeden wiersz to wiersz pliku shop/order_status_history.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.shop_customers (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    customer_ref text,
    email text,
    first_name text,
    last_name text,
    phone text,
    street text,
    city text,
    postal_code text,
    segment text,
    segment_since text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_customers IS 'Jeden wiersz to wiersz pliku shop/customers.csv (kontrakt, etap 5)';
COMMENT ON COLUMN staging.shop_customers.email IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_customers.first_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_customers.last_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_customers.phone IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.shop_customers.street IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';

CREATE TABLE IF NOT EXISTS staging.shop_offers (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    offer_code text,
    sku_code text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_offers IS 'Jeden wiersz to wiersz pliku shop/offers.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.shop_prices (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    offer_code text,
    valid_from text,
    list_price_net_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_prices IS 'Jeden wiersz to wiersz pliku shop/prices.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.shop_promotions (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    promotion_code text,
    promotion_name text,
    valid_from text,
    valid_to text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.shop_promotions IS 'Jeden wiersz to wiersz pliku shop/promotions.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_orders (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    order_type text,
    rma_case_number text,
    customer_ref text,
    ordered_at text,
    basket_discount_pln text,
    shipping_fee_pln text,
    order_net_pln text,
    order_commission_net_pln text,
    delivery_name text,
    delivery_phone text,
    delivery_street text,
    delivery_city text,
    delivery_postal_code text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_orders IS 'Jeden wiersz to wiersz pliku marketplace/orders.csv (kontrakt, etap 5)';
COMMENT ON COLUMN staging.marketplace_orders.delivery_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_orders.delivery_phone IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_orders.delivery_street IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';

CREATE TABLE IF NOT EXISTS staging.marketplace_order_lines (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    line_no text,
    offer_code text,
    quantity text,
    unit_price_net_pln text,
    product_discount_pln text,
    promotion_code text,
    original_order_number text,
    original_line_no text,
    commission_net_pln text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_order_lines IS 'Jeden wiersz to wiersz pliku marketplace/order_lines.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_payments (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    payment_id text,
    order_number text,
    confirmed_at text,
    amount_gross_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_payments IS 'Jeden wiersz to wiersz pliku marketplace/payments.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_order_status_history (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    order_number text,
    status_code text,
    changed_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_order_status_history IS 'Jeden wiersz to wiersz pliku marketplace/order_status_history.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_customers (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    customer_ref text,
    email text,
    first_name text,
    last_name text,
    phone text,
    street text,
    city text,
    postal_code text,
    segment text,
    segment_since text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_customers IS 'Jeden wiersz to wiersz pliku marketplace/customers.csv (kontrakt, etap 5)';
COMMENT ON COLUMN staging.marketplace_customers.email IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_customers.first_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_customers.last_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_customers.phone IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.marketplace_customers.street IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';

CREATE TABLE IF NOT EXISTS staging.marketplace_offers (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    offer_code text,
    sku_code text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_offers IS 'Jeden wiersz to wiersz pliku marketplace/offers.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_prices (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    offer_code text,
    valid_from text,
    list_price_net_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_prices IS 'Jeden wiersz to wiersz pliku marketplace/prices.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.marketplace_promotions (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    promotion_code text,
    promotion_name text,
    valid_from text,
    valid_to text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.marketplace_promotions IS 'Jeden wiersz to wiersz pliku marketplace/promotions.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_categories (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    category_code text,
    category_name text,
    parent_category_code text,
    slow_moving_days text,
    is_active text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_categories IS 'Jeden wiersz to wiersz pliku erp/categories.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_brands (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    brand_code text,
    brand_name text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_brands IS 'Jeden wiersz to wiersz pliku erp/brands.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_products (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    product_code text,
    product_name text,
    category_code text,
    brand_code text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_products IS 'Jeden wiersz to wiersz pliku erp/products.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_skus (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    sku_code text,
    product_code text,
    variant_name text,
    is_bundle text,
    is_seasonal text,
    is_active text,
    withdrawn_on text,
    updated_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_skus IS 'Jeden wiersz to wiersz pliku erp/skus.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_bundle_components (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    bundle_sku_code text,
    component_sku_code text,
    quantity text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_bundle_components IS 'Jeden wiersz to wiersz pliku erp/bundle_components.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_sku_ean (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    ean text,
    sku_code text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_sku_ean IS 'Jeden wiersz to wiersz pliku erp/sku_ean.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_warehouses (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    warehouse_code text,
    warehouse_name text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_warehouses IS 'Jeden wiersz to wiersz pliku erp/warehouses.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_goods_receipts (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    receipt_id text,
    warehouse_code text,
    sku_code text,
    received_on text,
    quantity text,
    unit_cost_pln text,
    is_cost_complete text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_goods_receipts IS 'Jeden wiersz to wiersz pliku erp/goods_receipts.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_stock (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    snapshot_date text,
    warehouse_code text,
    sku_code text,
    qty_physical text,
    qty_reserved text,
    qty_available text,
    qty_damaged text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_stock IS 'Jeden wiersz to wiersz pliku erp/stock_<warehouse_code>.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_shipments (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    shipment_id text,
    channel_code text,
    order_number text,
    warehouse_code text,
    carrier_code text,
    delivery_method text,
    split_reason text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_shipments IS 'Jeden wiersz to wiersz pliku erp/shipments.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_shipment_lines (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    shipment_id text,
    line_no text,
    quantity text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_shipment_lines IS 'Jeden wiersz to wiersz pliku erp/shipment_lines.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.erp_item_units (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    sku_code text,
    serial_number text,
    shipment_id text,
    line_no text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.erp_item_units IS 'Jeden wiersz to wiersz pliku erp/item_units.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.web_sessions (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    session_id text,
    started_at text,
    device text,
    utm_source text,
    utm_medium text,
    utm_campaign text,
    has_consent text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.web_sessions IS 'Jeden wiersz to wiersz pliku web/sessions.jsonl (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.web_events (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    event_id text,
    session_id text,
    event_type text,
    event_at text,
    offer_code text,
    cart_id text,
    order_number text,
    has_consent text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.web_events IS 'Jeden wiersz to wiersz pliku web/events.jsonl (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.web_carts (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    cart_id text,
    session_id text,
    created_at text,
    item_count text,
    order_number text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.web_carts IS 'Jeden wiersz to wiersz pliku web/carts.jsonl (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.ads_campaigns (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    campaign_code text,
    platform text,
    campaign_name text,
    utm_source text,
    utm_medium text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.ads_campaigns IS 'Jeden wiersz to wiersz pliku ads/campaigns.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.ads_campaign_costs (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    cost_date text,
    campaign_code text,
    cost_net_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.ads_campaign_costs IS 'Jeden wiersz to wiersz pliku ads/campaign_costs.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.carrier_carriers (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    carrier_code text,
    carrier_name text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.carrier_carriers IS 'Jeden wiersz to wiersz pliku carrier/carriers.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.carrier_shipment_status (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    shipment_id text,
    carrier_code text,
    response_at text,
    shipped_at text,
    delivered_at text,
    promised_delivery_on text,
    region text,
    cost_net_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.carrier_shipment_status IS 'Jeden wiersz to wiersz pliku carrier/shipment_status.jsonl (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.rma_cases (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    case_number text,
    channel_code text,
    order_number text,
    case_type text,
    source_type_code text,
    reported_at text,
    contact_name text,
    contact_email text,
    contact_phone text,
    description text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.rma_cases IS 'Jeden wiersz to wiersz pliku rma/cases.csv (kontrakt, etap 5)';
COMMENT ON COLUMN staging.rma_cases.contact_name IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.rma_cases.contact_email IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.rma_cases.contact_phone IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';
COMMENT ON COLUMN staging.rma_cases.description IS 'DANE OSOBOWE: zostaje w staging (ADR-006)';

CREATE TABLE IF NOT EXISTS staging.rma_case_lines (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    channel_code text,
    case_number text,
    line_no text,
    order_line_no text,
    quantity text,
    serial_number text,
    reported_reason_code text,
    verified_reason_code text,
    resolution_code text,
    fulfilment_method text,
    reported_on text,
    verified_on text,
    decided_on text,
    returned_to_sale_on text,
    correction_net_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.rma_case_lines IS 'Jeden wiersz to wiersz pliku rma/case_lines.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.rma_case_status_history (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    channel_code text,
    case_number text,
    status_code text,
    changed_at text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.rma_case_status_history IS 'Jeden wiersz to wiersz pliku rma/case_status_history.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.rma_reason_codes (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    source_system text,
    source_code text,
    reason_code text,
    reason_name text,
    is_quality text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.rma_reason_codes IS 'Jeden wiersz to wiersz pliku rma/reason_codes.csv (kontrakt, etap 5)';

CREATE TABLE IF NOT EXISTS staging.plan_sales_plan (
    load_file_id  bigint   NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no        integer  NOT NULL CHECK (row_no > 0),
    run_id        bigint   NOT NULL REFERENCES staging.load_run(run_id),
    plan_month text,
    channel_code text,
    plan_version text,
    net_plan_pln text,
    PRIMARY KEY (load_file_id, row_no)
);
COMMENT ON TABLE staging.plan_sales_plan IS 'Jeden wiersz to wiersz pliku plan/sales_plan.csv (kontrakt, etap 5)';

COMMENT ON COLUMN staging.marketplace_orders.customer_ref IS 'DANE OSOBOWE: login kupującego w marketplace (ADR-006)';
COMMENT ON COLUMN staging.marketplace_customers.customer_ref IS 'DANE OSOBOWE: login kupującego w marketplace (ADR-006)';

COMMIT;
