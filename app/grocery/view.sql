-- Example Snowflake view. Adapt the two input contracts first.
-- One calendar row per active store/SKU/day, including days with no sales.
-- finalized means the sales ledger for the day reconciled successfully.
-- Day boundaries follow Europe/Stockholm. Never fill unconfirmed actuals with zero.
CREATE VIEW SALES_FORECAST_V AS
WITH daily AS (
 SELECT store_id,sku,sales_day,SUM(units_sold) AS units
 FROM POS_SALES_LINES WHERE status='COMPLETED'
 GROUP BY store_id,sku,sales_day
)
SELECT c.store_id,c.sku,c.sales_day,
 CASE WHEN c.finalized THEN COALESCE(d.units,0) END AS units,
 c.promo_flag AS promo,c.planned_net_price_sek AS net_price_sek
FROM SALES_CALENDAR c LEFT JOIN daily d USING(store_id,sku,sales_day)
WHERE c.in_forecast_cohort;
