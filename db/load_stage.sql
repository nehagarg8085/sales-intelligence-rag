-- Optional alternative to Snowsight. Use a Snowflake CLI session in your sandbox.
-- Create DEMO_DAILY_SALES first. Use a fresh sandbox for each complete sample.
CREATE STAGE PROMO_DEMO_STAGE
  FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                 EMPTY_FIELD_AS_NULL = TRUE ERROR_ON_COLUMN_COUNT_MISMATCH = TRUE);
-- Edit this local path first. Use a file generated for your intended business date.
PUT file:///absolute/path/promotion_daily.csv @PROMO_DEMO_STAGE AUTO_COMPRESS=FALSE;
-- Check the returned errors before proceeding.
COPY INTO DEMO_DAILY_SALES FROM @PROMO_DEMO_STAGE
  FILES=('promotion_daily.csv') VALIDATION_MODE=RETURN_ERRORS;
-- Run only after validation succeeded.
COPY INTO DEMO_DAILY_SALES FROM @PROMO_DEMO_STAGE
  FILES=('promotion_daily.csv') ON_ERROR=ABORT_STATEMENT;
