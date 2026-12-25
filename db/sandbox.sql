-- Sandbox only. Use a NEW empty schema, not the production transaction schema.
-- Step 1. Run this block as the sandbox owner.
CREATE TABLE DEMO_DAILY_SALES (
    channel VARCHAR(128) NOT NULL,
    sku VARCHAR(128) NOT NULL,
    sales_day DATE NOT NULL,
    units NUMBER(20,4),
    promo NUMBER(10,4) NOT NULL,
    net_price NUMBER(16,4) NOT NULL,
    currency VARCHAR(3) NOT NULL,
    data_kind VARCHAR(16) NOT NULL
);

-- Step 2. Use Snowsight to load the generated CSV into DEMO_DAILY_SALES.
-- Skip its header, match columns in order and treat empty fields as NULL.
-- Alternatively use db/load_stage.sql from a Snowflake CLI session.
-- Step 3. Run this block in the same schema. Keep the synthetic label explicit.
CREATE VIEW SALES_FORECAST_V AS
SELECT channel AS store_id, sku, sales_day, units, promo, net_price, currency, data_kind
FROM DEMO_DAILY_SALES
WHERE data_kind = 'synthetic';

-- Step 4. Expect four rows and 147, 147, 140, 7 on each row.
SELECT store_id,sku,COUNT(*) AS records,COUNT(DISTINCT sales_day) AS days,
       COUNT(units) AS historical_counts,COUNT(*)-COUNT(units) AS planned_days
FROM SALES_FORECAST_V
GROUP BY store_id,sku
ORDER BY store_id;
