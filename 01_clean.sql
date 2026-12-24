-- Raw tables loaded by run_pipeline.py: raw_orders, stores, customers, assignment, rider_cost
-- Step 1: UTC (suffix Z, legacy_pos) -> IST (+5:30). app rows are already IST.
CREATE TABLE typed AS
SELECT order_id, REPLACE(order_id,'-R','') AS base_id, customer_id, store_id, source_system, status,
       CASE WHEN created_at LIKE '%Z'
            THEN datetime(REPLACE(REPLACE(created_at,'T',' '),'Z',''), '+330 minutes')
            ELSE created_at END AS ist,
       CAST(gmv AS REAL) gmv, CAST(discount AS REAL) discount, CAST(delivery_fee AS REAL) delivery_fee,
       promo_code, CAST(promised_minutes AS REAL) promised_minutes,
       CAST(NULLIF(delivered_minutes,'') AS REAL) delivered_minutes, is_test
FROM raw_orders;

-- Step 2: one row per order_id (copies from app and legacy_pos, and repeated refund rows)
CREATE TABLE dedup AS
SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system) rn FROM typed)
WHERE rn = 1;

-- Step 3: remove test orders
CREATE TABLE no_test AS SELECT * FROM dedup WHERE is_test <> 'True' AND customer_id <> 'C_TEST_QA';

-- Step 4: refunds (negative rows, id = <order_id>-R) summed per original order
CREATE TABLE refunds AS SELECT base_id, -SUM(gmv) AS refund FROM no_test WHERE status='REFUNDED' GROUP BY base_id;

-- Step 5: delivered orders; city taken from the store master (fixes 13 spellings)
CREATE TABLE orders AS
SELECT d.order_id, d.customer_id, d.store_id, s.city, d.ist, DATE(d.ist) AS day,
       CAST(strftime('%H',d.ist) AS INTEGER) AS hour,
       CASE WHEN CAST(strftime('%H',d.ist) AS INTEGER) < 4 THEN 'night' ELSE 'day' END AS period,
       CASE WHEN d.ist >= '2026-09-28 00:00:00' THEN 1 ELSE 0 END AS since_launch,
       d.gmv, d.discount, d.delivery_fee, COALESCE(r.refund,0) AS refund,
       d.promised_minutes, d.delivered_minutes,
       CASE WHEN d.delivered_minutes <= d.promised_minutes THEN 1.0 ELSE 0.0 END AS on_time,
       a.experiment_group,
       0.22*(d.gmv-d.discount)+d.delivery_fee AS net_revenue,
       rc.rider_cost, 7.0 AS packaging
FROM no_test d
JOIN stores s USING (store_id)
JOIN rider_cost rc ON rc.hour = CAST(strftime('%H',d.ist) AS INTEGER)
LEFT JOIN refunds r ON r.base_id = d.order_id
LEFT JOIN assignment a ON a.customer_id = d.customer_id
WHERE d.status = 'DELIVERED';

-- Night store cost: every night-enabled store, every night since launch (also nights with 0 orders)
CREATE TABLE store_nights AS
WITH RECURSIVE n(day) AS (
  SELECT '2026-09-28' UNION ALL SELECT DATE(day,'+1 day') FROM n
  WHERE day < (SELECT MAX(day) FROM orders))
SELECT s.store_id, s.city, n.day, 2300.0 AS cost FROM stores s CROSS JOIN n WHERE s.night_enabled='True';

-- Night store cost allocated per night order within each city and week (totals stay exact)
CREATE TABLE city_week_cost AS
SELECT c.city, c.wk, c.cost / o.n AS per_order
FROM (SELECT city, CAST((julianday(day)-julianday('2026-09-28'))/7 AS INTEGER) wk, SUM(cost) cost
      FROM store_nights GROUP BY 1,2) c
JOIN (SELECT city, CAST((julianday(day)-julianday('2026-09-28'))/7 AS INTEGER) wk, COUNT(*) n
      FROM orders WHERE since_launch=1 AND period='night' GROUP BY 1,2) o USING (city, wk);

CREATE TABLE orders_margin AS
SELECT o.*, COALESCE(c.per_order,0) AS store_cost,
       o.net_revenue - o.rider_cost - o.packaging - COALESCE(c.per_order,0) AS margin
FROM orders o
LEFT JOIN city_week_cost c ON c.city=o.city AND o.since_launch=1 AND o.period='night'
     AND c.wk = CAST((julianday(o.day)-julianday('2026-09-28'))/7 AS INTEGER);
