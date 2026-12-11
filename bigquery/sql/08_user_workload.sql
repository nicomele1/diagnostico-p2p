-- K11 and K12: workload per human user and month, and the share of the top decile.
CREATE OR REPLACE VIEW `p2p.user_workload` AS
SELECT
    user_name,
    DATE_TRUNC(DATE(ts), MONTH) AS month,
    COUNT(*) AS events,
    COUNT(DISTINCT case_id) AS items,
    SUM(CASE WHEN activity IN ('Record Invoice Receipt', 'Remove Payment Block', 'Set Payment Block', 'Clear Invoice', 'Change Price', 'Change Quantity', 'Cancel Invoice Receipt', 'Record Subsequent Invoice', 'Cancel Subsequent Invoice') THEN 1 ELSE 0 END) AS ap_events
FROM `p2p.events_clean`
WHERE is_human = 1 AND is_anomaly = 0
GROUP BY user_name, DATE_TRUNC(DATE(ts), MONTH);
