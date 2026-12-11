-- All KPI values with their traffic light. Ratio KPIs come from kpi_values; K03 (median days),
-- K11 (workload concentration) and K12 (median events per user) are added here so every KPI is in
-- one table. Green: meets the target. Yellow: within yellow_band (relative) of the target.
-- Red: otherwise. Informative KPIs (no target) get a NULL status.
{{ create('kpi_status') }}
WITH extra AS (
    SELECT 'K03' AS kpi_id, CASE WHEN flow = 'Total' THEN 'total' ELSE 'flow' END AS cut,
           flow AS cut_value, CAST(NULL AS DATE) AS month,
           CASE WHEN flow = 'Total' THEN CAST(NULL AS {{ str_type() }}) ELSE flow END AS flow,
           CAST(NULL AS {{ int_type() }}) AS numerator, paid_invoices AS denominator,
           CAST(pay_median_days AS {{ float_type() }}) AS value
    FROM {{ ref('cycle_stats') }}
    UNION ALL
    SELECT 'K11', CASE WHEN period = 'Total' THEN 'total' ELSE 'month' END, period,
           CASE WHEN period = 'Total' THEN CAST(NULL AS DATE) ELSE CAST(period AS DATE) END,
           CAST(NULL AS {{ str_type() }}), top10_events, human_events, top10_share
    FROM {{ ref('workload_concentration') }}
    UNION ALL
    SELECT 'K12', CASE WHEN period = 'Total' THEN 'total' ELSE 'month' END, period,
           CASE WHEN period = 'Total' THEN CAST(NULL AS DATE) ELSE CAST(period AS DATE) END,
           CAST(NULL AS {{ str_type() }}), CAST(NULL AS {{ int_type() }}), users,
           CAST(median_events_per_user_month AS {{ float_type() }})
    FROM {{ ref('workload_concentration') }}
),
all_values AS (
    SELECT kpi_id, cut, cut_value, month, flow, numerator, denominator, value
    FROM {{ ref('kpi_values') }}
    UNION ALL
    SELECT * FROM extra
)
SELECT
    v.*,
    t.kpi_name,
    t.dimension,
    t.direction,
    t.target,
    CASE
        WHEN t.target IS NULL THEN NULL
        WHEN t.direction = 'higher_better' AND v.value >= t.target THEN 'verde'
        WHEN t.direction = 'higher_better' AND v.value >= t.target * (1 - t.yellow_band) THEN 'amarillo'
        WHEN t.direction = 'lower_better' AND v.value <= t.target THEN 'verde'
        WHEN t.direction = 'lower_better' AND v.value <= t.target * (1 + t.yellow_band) THEN 'amarillo'
        ELSE 'rojo'
    END AS status
FROM all_values AS v
JOIN {{ ref('kpi_targets') }} AS t ON t.kpi_id = v.kpi_id;
