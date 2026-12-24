-- Reconcile additive measures before comparing campaigns.
SELECT currency_code, COUNT(*) AS fact_rows, SUM(impressions) AS impressions,
       SUM(clicks) AS clicks, SUM(spend_cents)/100.0 AS spend,
       SUM(conversions) AS conversions, SUM(assists) AS assists
FROM fact_ad_performance GROUP BY currency_code;

-- Spend with no recorded conversions over the entire report period.
SELECT customer_id, account_number, campaign_name, currency_code,
       SUM(clicks) AS clicks, SUM(spend) AS spend
FROM v_campaign_daily
GROUP BY customer_id, account_number, campaign_name, currency_code
HAVING SUM(conversions) = 0 AND SUM(spend) > 0
ORDER BY currency_code, spend DESC LIMIT 10;

-- Compare traffic by device. Recompute ratios at the requested grain.
SELECT d.device_type, f.currency_code, SUM(f.impressions) AS impressions,
       SUM(f.clicks) AS clicks, SUM(f.conversions) AS conversions,
       ROUND(100.0 * SUM(f.clicks) / NULLIF(SUM(f.impressions), 0), 2) AS ctr_pct
FROM fact_ad_performance f JOIN dim_delivery d ON f.delivery_key=d.delivery_key
GROUP BY d.device_type, f.currency_code ORDER BY impressions DESC;
