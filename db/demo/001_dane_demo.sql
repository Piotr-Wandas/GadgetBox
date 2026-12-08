BEGIN;

INSERT INTO core.channel (channel_code, channel_name)
VALUES ('SHOP', 'Sklep własny'), ('MARKETPLACE', 'Marketplace')
ON CONFLICT DO NOTHING;

INSERT INTO core.product_variant (sku, product_name, brand, category)
VALUES ('GB-DEMO-SKU', 'Ładowarka USB-C', 'GadgetBox Demo', 'Ładowarki')
ON CONFLICT DO NOTHING;

INSERT INTO core.sales_order (channel_code, order_number, ordered_at, paid_at, order_status)
VALUES ('SHOP', 'GB-DEMO-001', '2026-10-15 12:00+02', '2026-10-15 12:10+02', 'delivered')
ON CONFLICT DO NOTHING;

INSERT INTO core.sales_order_line (order_id, line_no, sku, quantity, line_net_pln)
SELECT order_id, 1, 'GB-DEMO-SKU', 3, 300.00
FROM core.sales_order
WHERE channel_code = 'SHOP' AND order_number = 'GB-DEMO-001'
ON CONFLICT DO NOTHING;

INSERT INTO core.rma_case (source_system, case_number, case_type, opened_at)
VALUES ('demo', 'GB-DEMO-ZW', 'withdrawal', '2026-11-05 09:00+01'),
       ('demo', 'GB-DEMO-RE', 'complaint', '2026-11-08 10:00+01')
ON CONFLICT DO NOTHING;

INSERT INTO core.rma_case_line (case_id, line_no, order_line_id, unit_ref, quantity, outcome, received_at)
SELECT rma.case_id, 1, sales.order_line_id, fixture.unit_ref, 1, fixture.outcome, fixture.received_at
FROM (VALUES
    ('GB-DEMO-ZW', 'SN-1', 'accepted', '2026-11-10 11:00+01'::timestamptz),
    ('GB-DEMO-RE', 'SN-2', 'pending', NULL::timestamptz)
) AS fixture(case_number, unit_ref, outcome, received_at)
JOIN core.rma_case AS rma ON rma.source_system = 'demo' AND rma.case_number = fixture.case_number
CROSS JOIN mart.v_sales_line AS sales
WHERE sales.channel_code = 'SHOP' AND sales.order_number = 'GB-DEMO-001'
  AND sales.sku = 'GB-DEMO-SKU'
ON CONFLICT DO NOTHING;

COMMIT;
