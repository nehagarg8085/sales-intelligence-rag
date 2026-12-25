-- Map both sources, close-of-day rules and the actual single currency before applying.
-- Diagram 07 | Combine checkout lines with every selected day in the sales calendar
-- flowchart LR
--   A["Completed receipts"] --> B["Sum units by channel, SKU and date"]
--   C["Calendar including days with no receipts"] --> D["Left join"]
--   B --> D
--   D --> E{"Day confirmed?"}
--   E -->|No| F["Unknown units"]
--   E -->|Yes| G["Confirmed sum or zero if no lines"]
-- End diagram
CREATE VIEW SALES_FORECAST_V AS
WITH daily AS (
    SELECT store_id, sku, sales_day,
           SUM(units_sold) AS units,
           MAX(CASE WHEN units_sold IS NULL OR units_sold < 0 OR units_sold <> FLOOR(units_sold)
                    THEN 1 ELSE 0 END) AS invalid_sale
    FROM POS_SALES_LINES
    WHERE status = 'COMPLETED'
    GROUP BY store_id, sku, sales_day
)
SELECT calendar.store_id, calendar.sku, calendar.sales_day,
       CASE WHEN daily.invalid_sale = 1 THEN NULL
            WHEN calendar.finalized THEN COALESCE(daily.units, 0)
            ELSE NULL END AS units,
       calendar.promo_flag AS promo,
       calendar.planned_net_price AS net_price,
       'SEK' AS currency,
       'observed' AS data_kind
FROM SALES_CALENDAR AS calendar
LEFT JOIN daily USING (store_id, sku, sales_day)
WHERE calendar.in_forecast_cohort;
