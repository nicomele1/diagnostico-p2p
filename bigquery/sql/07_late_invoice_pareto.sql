-- Pareto of the primary causes of invoices not paid within the service level (K02 breaches),
-- overall and by flow.
CREATE OR REPLACE VIEW `p2p.late_invoice_pareto` AS
WITH late AS (
    SELECT 'Total' AS flow_cut, late_cause FROM `p2p.invoice_facts` WHERE late_cause IS NOT NULL
    UNION ALL
    SELECT flow, late_cause FROM `p2p.invoice_facts` WHERE late_cause IS NOT NULL
),
counts AS (
    SELECT flow_cut, late_cause, COUNT(*) AS invoices FROM late GROUP BY flow_cut, late_cause
)
SELECT
    flow_cut,
    late_cause,
    invoices,
    CAST(invoices AS FLOAT64) / SUM(invoices) OVER (PARTITION BY flow_cut) AS share,
    CAST(SUM(invoices) OVER (
        PARTITION BY flow_cut ORDER BY invoices DESC, late_cause
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS FLOAT64) / SUM(invoices) OVER (PARTITION BY flow_cut) AS cumulative_share,
    ROW_NUMBER() OVER (PARTITION BY flow_cut ORDER BY invoices DESC, late_cause) AS rank_in_flow
FROM counts;
