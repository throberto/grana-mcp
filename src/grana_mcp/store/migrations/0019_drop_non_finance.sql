-- v19: this fork keeps only finances. Drop the tables of the removed features
-- (kitchen, receipts, prices, water, web chat and push notifications).
-- Children before parents, so foreign keys never block a drop.
DROP TABLE IF EXISTS receipt_lines;
DROP TABLE IF EXISTS receipts;
DROP TABLE IF EXISTS price_obs;
DROP TABLE IF EXISTS price_wanted;
DROP TABLE IF EXISTS price_fetch;
DROP TABLE IF EXISTS price_lookups;
DROP TABLE IF EXISTS price_category;
DROP TABLE IF EXISTS product_categories;
DROP TABLE IF EXISTS product_sizes;
DROP TABLE IF EXISTS item_brands;
DROP TABLE IF EXISTS item_units;
DROP TABLE IF EXISTS shop_places;
DROP TABLE IF EXISTS markets;
DROP TABLE IF EXISTS meal_log;
DROP TABLE IF EXISTS meal_plan;
DROP TABLE IF EXISTS day_log;
DROP TABLE IF EXISTS weight_log;
DROP TABLE IF EXISTS diet_rules;
DROP TABLE IF EXISTS diet_people;
DROP TABLE IF EXISTS water_log;
DROP TABLE IF EXISTS water_settings;
DROP TABLE IF EXISTS chat_messages;
DROP TABLE IF EXISTS chat_threads;
DROP TABLE IF EXISTS chat_usage;
DROP TABLE IF EXISTS notify_sent;
DROP TABLE IF EXISTS push_subscriptions;
