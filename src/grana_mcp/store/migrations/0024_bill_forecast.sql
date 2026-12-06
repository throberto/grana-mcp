-- v24: bill month the bank forecasts for each card transaction (Pluggy
-- creditCardMetadata.billForecastDate, "YYYY-MM") and the closed bill it is on
-- (creditCardMetadata.billId).
ALTER TABLE transactions ADD COLUMN bill_month TEXT;
ALTER TABLE transactions ADD COLUMN bill_id TEXT;
