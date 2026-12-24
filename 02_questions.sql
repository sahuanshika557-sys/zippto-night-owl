-- Q1. Delivered orders after cleaning (16 weeks)
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2. Net GMV by city since launch, ranked
SELECT city, ROUND(SUM(gmv-refund),2) AS net_gmv FROM orders WHERE since_launch=1 GROUP BY city ORDER BY net_gmv DESC;

-- Q3. Night share of orders since launch (%)
SELECT ROUND(100.0*SUM(period='night')/COUNT(*),2) AS night_share_pct FROM orders WHERE since_launch=1;

-- Q4. AOV night vs day since launch
SELECT period, ROUND(AVG(gmv),2) AS aov FROM orders WHERE since_launch=1 GROUP BY period;

-- Q5. On-time % night vs day since launch
SELECT period, ROUND(100*AVG(on_time),2) AS on_time_pct FROM orders WHERE since_launch=1 GROUP BY period;

-- Q6. Contribution margin per order, night vs day since launch
WITH o AS (
  SELECT period, COUNT(*) n, SUM(net_revenue-rider_cost-packaging) cm FROM orders WHERE since_launch=1 GROUP BY period)
SELECT period, ROUND((cm - CASE WHEN period='night' THEN (SELECT SUM(cost) FROM store_nights) ELSE 0 END)/n, 2) AS margin_per_order
FROM o;

-- Q7. City with the most negative margin per night order
SELECT city, ROUND(AVG(margin),2) AS night_margin_per_order FROM orders_margin
WHERE since_launch=1 AND period='night' GROUP BY city ORDER BY night_margin_per_order;

-- Q8. Night repeat rate (%)
SELECT ROUND(100.0*SUM(n>=2)/COUNT(*),2) AS night_repeat_pct FROM
 (SELECT customer_id, COUNT(*) n FROM orders WHERE since_launch=1 AND period='night' GROUP BY customer_id);

-- Q9. Refund rate (% of GMV) night vs day since launch
SELECT period, ROUND(100*SUM(refund)/SUM(gmv),3) AS refund_rate_pct FROM orders WHERE since_launch=1 GROUP BY period;

-- Q10. Duplicate order rows removed (raw, includes 17 repeated test rows)
SELECT (SELECT COUNT(*) FROM typed) - (SELECT COUNT(*) FROM dedup) AS duplicate_rows_removed;

-- Q11. Raw rows stamped in UTC
SELECT COUNT(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12. Night orders per assigned user since launch, and lift
WITH t AS (
  SELECT a.experiment_group g, COUNT(*) users, SUM(COALESCE(o.n,0))*1.0/COUNT(*) per_user
  FROM assignment a LEFT JOIN
   (SELECT customer_id, COUNT(*) n FROM orders WHERE since_launch=1 AND period='night' GROUP BY customer_id) o USING (customer_id)
  GROUP BY g)
SELECT ROUND(f.per_user,4) free_delivery, ROUND(c.per_user,4) control, ROUND(100*(f.per_user/c.per_user-1),2) lift_pct
FROM t f, t c WHERE f.g='free_delivery' AND c.g='control';
