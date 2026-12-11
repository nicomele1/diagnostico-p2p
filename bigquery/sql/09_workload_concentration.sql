-- K11 per month and in total: share of human events done by the top 10 % of users by volume
-- (the top decile has CEIL(0.1 * users) users). K12 companion: median events per user-month.
CREATE OR REPLACE VIEW `p2p.workload_concentration` AS
WITH per_month AS (
    SELECT CAST(month AS STRING) AS period, user_name, events FROM `p2p.user_workload`
),
total AS (
    SELECT 'Total' AS period, user_name, SUM(events) AS events
    FROM `p2p.user_workload` GROUP BY user_name
),
u AS (SELECT * FROM per_month UNION ALL SELECT * FROM total),
ranked AS (
    SELECT
        period, user_name, events,
        ROW_NUMBER() OVER (PARTITION BY period ORDER BY events DESC, user_name) AS rk,
        COUNT(*) OVER (PARTITION BY period) AS n_users
    FROM u
),
concentration AS (
    SELECT
        period,
        MAX(n_users) AS users,
        SUM(events) AS human_events,
        SUM(CASE WHEN rk <= CEIL(0.1 * n_users) THEN events ELSE 0 END) AS top10_events
    FROM ranked
    GROUP BY period
),
user_month_median AS (
    SELECT period, APPROX_QUANTILES(events, 100)[OFFSET(50)] AS median_events_per_user_month
    FROM per_month GROUP BY period
    UNION ALL
    SELECT 'Total', APPROX_QUANTILES(events, 100)[OFFSET(50)] FROM per_month
)
SELECT
    c.period,
    c.users,
    c.human_events,
    c.top10_events,
    CAST(c.top10_events AS FLOAT64) / c.human_events AS top10_share,
    m.median_events_per_user_month
FROM concentration AS c
JOIN user_month_median AS m ON m.period = c.period;
