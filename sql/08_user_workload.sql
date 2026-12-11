-- K11 and K12: workload per human user and month, and the share of the top decile.
{{ create('user_workload') }}
SELECT
    user_name,
    {{ month(ts) }} AS month,
    COUNT(*) AS events,
    COUNT(DISTINCT case_id) AS items,
    SUM(CASE WHEN activity IN {{ in_set('accounts_payable') }} THEN 1 ELSE 0 END) AS ap_events
FROM {{ ref('events_clean') }}
WHERE is_human = 1 AND is_anomaly = 0
GROUP BY user_name, {{ month(ts) }};
