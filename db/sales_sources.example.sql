-- Empty sandbox schema only. Existing production sources should be mapped in view.sql.
-- Use a warehouse owner role for setup. Never give DDL or write access to the trainer.
CREATE TABLE POS_SALES_LINES (
    store_id VARCHAR(128) NOT NULL,
    sku VARCHAR(128) NOT NULL,
    sales_day DATE NOT NULL,
    units_sold NUMBER(12, 0),
    status VARCHAR(32) NOT NULL
);
CREATE TABLE SALES_CALENDAR (
    store_id VARCHAR(128) NOT NULL,
    sku VARCHAR(128) NOT NULL,
    sales_day DATE NOT NULL,
    finalized BOOLEAN NOT NULL,
    promo_flag NUMBER(1, 0) NOT NULL,
    planned_net_price_sek NUMBER(12, 2) NOT NULL,
    in_forecast_cohort BOOLEAN NOT NULL
);
