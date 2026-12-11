-- Ratio KPIs for every cut. cut = total | month | flow | item_type | company | vendor | month_flow.
-- month and flow are filled whenever the cut has them, so the Excel selector and Looker Studio can
-- filter directly.
CREATE OR REPLACE VIEW `p2p.kpi_values` AS
WITH o AS (SELECT * FROM `p2p.kpi_observations`),
cuts AS (
    SELECT kpi_id, 'total' AS cut, 'Total' AS cut_value, CAST(NULL AS DATE) AS month,
           CAST(NULL AS STRING) AS flow, SUM(numerator) AS numerator, COUNT(*) AS denominator
    FROM o GROUP BY kpi_id
    UNION ALL
    SELECT kpi_id, 'month', CAST(month AS STRING), month, CAST(NULL AS STRING),
           SUM(numerator), COUNT(*)
    FROM o WHERE month IS NOT NULL GROUP BY kpi_id, month
    UNION ALL
    SELECT kpi_id, 'flow', flow, CAST(NULL AS DATE), flow, SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, flow
    UNION ALL
    SELECT kpi_id, 'item_type', item_type, CAST(NULL AS DATE), CAST(NULL AS STRING),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, item_type
    UNION ALL
    SELECT kpi_id, 'company', company, CAST(NULL AS DATE), CAST(NULL AS STRING),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, company
    UNION ALL
    SELECT kpi_id, 'vendor', vendor, CAST(NULL AS DATE), CAST(NULL AS STRING),
           SUM(numerator), COUNT(*)
    FROM o GROUP BY kpi_id, vendor
    UNION ALL
    SELECT kpi_id, 'month_flow', CONCAT(CAST(month AS STRING), ' | ', flow), month, flow,
           SUM(numerator), COUNT(*)
    FROM o WHERE month IS NOT NULL GROUP BY kpi_id, month, flow
)
SELECT
    kpi_id, cut, cut_value, month, flow, numerator, denominator,
    CAST(numerator AS FLOAT64) / denominator AS value
FROM cuts;
