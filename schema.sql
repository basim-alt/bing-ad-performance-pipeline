CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER NOT NULL PRIMARY KEY,
    report_date DATE NOT NULL,
    calendar_year INTEGER NOT NULL,
    month_number INTEGER NOT NULL,
    day_of_month INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_account (
    account_key INTEGER NOT NULL PRIMARY KEY,
    customer_id VARCHAR(255) NOT NULL,
    account_number VARCHAR(255) NOT NULL,
    account_name VARCHAR(255) NOT NULL,
    account_status VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_campaign (
    campaign_key INTEGER NOT NULL PRIMARY KEY,
    customer_id VARCHAR(255) NOT NULL,
    account_number VARCHAR(255) NOT NULL,
    campaign_name VARCHAR(255) NOT NULL,
    campaign_status VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_ad_group (
    ad_group_key INTEGER NOT NULL PRIMARY KEY,
    account_number VARCHAR(255) NOT NULL,
    ad_group_id VARCHAR(255) NOT NULL,
    ad_group_name VARCHAR(255) NOT NULL,
    ad_group_status VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_ad (
    ad_key INTEGER NOT NULL PRIMARY KEY,
    account_number VARCHAR(255) NOT NULL,
    ad_id VARCHAR(255) NOT NULL,
    ad_description TEXT,
    ad_status VARCHAR(255),
    ad_title TEXT,
    ad_type VARCHAR(255),
    tracking_template TEXT,
    custom_parameters TEXT,
    final_mobile_url TEXT,
    final_url TEXT,
    display_url TEXT,
    final_app_url TEXT,
    destination_url TEXT
);

CREATE TABLE IF NOT EXISTS dim_delivery (
    delivery_key INTEGER NOT NULL PRIMARY KEY,
    distribution VARCHAR(255) NOT NULL,
    placement VARCHAR(255) NOT NULL,
    device_type VARCHAR(255) NOT NULL,
    device_os VARCHAR(255) NOT NULL,
    delivered_match VARCHAR(255) NOT NULL,
    bid_match VARCHAR(255) NOT NULL,
    ad_language VARCHAR(255) NOT NULL,
    network VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_ad_performance (
    date_key INTEGER NOT NULL,
    account_key INTEGER NOT NULL,
    campaign_key INTEGER NOT NULL,
    ad_group_key INTEGER NOT NULL,
    ad_key INTEGER NOT NULL,
    delivery_key INTEGER NOT NULL,
    currency_code CHAR(3) NOT NULL,
    impressions BIGINT NOT NULL,
    clicks BIGINT NOT NULL,
    spend_cents BIGINT NOT NULL,
    avg_position DECIMAL(10,4),
    conversions BIGINT NOT NULL,
    assists BIGINT NOT NULL,
    source_line INTEGER NOT NULL,
    PRIMARY KEY (date_key, account_key, campaign_key, ad_group_key, ad_key, delivery_key, currency_code),
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (account_key) REFERENCES dim_account (account_key),
    FOREIGN KEY (campaign_key) REFERENCES dim_campaign (campaign_key),
    FOREIGN KEY (ad_group_key) REFERENCES dim_ad_group (ad_group_key),
    FOREIGN KEY (ad_key) REFERENCES dim_ad (ad_key),
    FOREIGN KEY (delivery_key) REFERENCES dim_delivery (delivery_key)
);

CREATE VIEW IF NOT EXISTS v_campaign_daily AS
SELECT d.report_date, a.customer_id, a.account_number, a.account_name,
       c.campaign_name, f.currency_code,
       SUM(f.impressions) AS impressions, SUM(f.clicks) AS clicks,
       SUM(f.spend_cents) / 100.0 AS spend,
       SUM(f.conversions) AS conversions, SUM(f.assists) AS assists,
       100.0 * SUM(f.clicks) / NULLIF(SUM(f.impressions), 0) AS ctr_pct,
       SUM(f.spend_cents) / 100.0 / NULLIF(SUM(f.clicks), 0) AS cpc,
       SUM(f.spend_cents) / 100.0 / NULLIF(SUM(f.conversions), 0) AS cpa,
       SUM(f.avg_position * f.impressions) / NULLIF(SUM(f.impressions), 0) AS weighted_position
FROM fact_ad_performance f
JOIN dim_date d ON d.date_key = f.date_key
JOIN dim_account a ON a.account_key = f.account_key
JOIN dim_campaign c ON c.campaign_key = f.campaign_key
GROUP BY d.report_date, a.customer_id, a.account_number, a.account_name,
         c.campaign_name, f.currency_code;
