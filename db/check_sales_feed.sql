-- Read-only preflight. Align Europe/Stockholm with the configured market.
SET first_day = TO_DATE(CONVERT_TIMEZONE('Europe/Stockholm', CURRENT_TIMESTAMP()));
SELECT store_id, sku, currency, data_kind, COUNT(*) AS rows_seen, COUNT(DISTINCT sales_day) AS days_seen,
       COUNT(units) AS days_with_sales_counts,
       SUM(IFF(sales_day >= $first_day AND units IS NOT NULL, 1, 0)) AS leaked_days,
       SUM(IFF(sales_day < $first_day AND units IS NULL, 1, 0)) AS missing_days,
       SUM(IFF(promo IS NULL OR promo NOT IN (0, 1)
           OR net_price IS NULL OR net_price <= 0, 1, 0)) AS invalid_plans
FROM SALES_FORECAST_V
WHERE sales_day >= DATEADD(day, -140, $first_day)
  AND sales_day < DATEADD(day, 7, $first_day)
GROUP BY store_id, sku, currency, data_kind
ORDER BY store_id, sku;
-- Expect 147, 147, 140, 0, 0, 0 and one result for EVERY approved channel/SKU pair.
