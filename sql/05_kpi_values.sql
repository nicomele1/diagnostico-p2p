-- Ratio KPIs for every cut. cut = total | month | flow | item_type | company | vendor | month_flow.
-- month and flow are filled whenever the cut has them, so the Excel selector and Looker Studio can
-- filter directly.
{{ create('kpi_values') }}
WITH o AS (SELECT * FROM {{ ref('kpi_observations') }}),
cuts AS (
    SELECT kpi_id, 'total' AS cut, 'Total' AS cut_value, CAST(NULL AS DATE) AS month,
           CAST(NULL AS {{ str_type() }}) AS flow, SUM(numerator) AS numerator, COUNT(*) AS denominator
    FROM o GROUP BY kpi_id
    UNION ALL
    SELECT kpi_id, 'month', {{ to_str(month) }}, month, CAST(NULL AS {{ str_type() }}),
           SUM(numerator), COUNT(*)
    FROM o WHERE month IS NOT NULL GROUP BY kpi_id, month
    UNION ALL
    SELECT kpi_id, 'flow', flow, CAST(NULL AS DATE), flow, SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, flow
    UNION ALL
    SELECT kpi_id, 'item_type', item_type, CAST(NULL AS DATE), CAST(NULL AS {{ str_type() }}),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, item_type
    UNION ALL
    SELECT kpi_id, 'company', company, CAST(NULL AS DATE), CAST(NULL AS {{ str_type() }}),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, company
    UNION ALL
    SELECT kpi_id, 'vendor', vendor, CAST(NULL AS DATE), CAST(NULL AS {{ str_type() }}),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, vendor
    UNION ALL
    SELECT kpi_id, 'month_flow', CONCAT({{ to_str(month) }}, ' | ', flow), month, flow,
           SUM(numerator), COUNT(*)
    FROM o WHERE month IS NOT NULL GROUP BY kpi_id, month, flow
)
SELECT
    kpi_id, cut, cut_value, month, flow, numerator, denominator,
    CAST(numerator AS {{ float_type() }}) / denominator AS value
FROM cuts;
