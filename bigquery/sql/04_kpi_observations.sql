-- Long table of KPI observations: one row per (KPI, unit of measure) with a 0/1 numerator.
-- Every ratio KPI is SUM(numerator) / COUNT(*) over its rows, for any cut. The month is the one of
-- the event that starts the measurement.
CREATE OR REPLACE VIEW `p2p.kpi_observations` AS
SELECT 'K01' AS kpi_id, case_id AS unit_id, created_month AS month, flow, item_type, company,
       vendor, cycle_ok AS numerator
FROM `p2p.case_facts` WHERE in_cycle_cohort = 1
UNION ALL
SELECT 'K02', CONCAT(case_id, '#', CAST(invoice_event_index AS STRING)), registered_month, flow,
       item_type, company, vendor, within_sla
FROM `p2p.invoice_facts` WHERE in_cohort = 1
UNION ALL
SELECT 'K04', case_id, first_invoice_month, flow, item_type, company, vendor, 1 - human_ap
FROM `p2p.case_facts` WHERE has_invoice = 1
UNION ALL
SELECT 'K05', case_id, first_invoice_month, flow, item_type, company, vendor,
       1 - human_ap_after_registration
FROM `p2p.case_facts` WHERE has_invoice = 1
UNION ALL
SELECT 'K06', case_id, created_month, flow, item_type, company, vendor, price_qty_change
FROM `p2p.case_facts`
UNION ALL
SELECT 'K07', case_id, created_month, flow, item_type, company, vendor, manual_unblock
FROM `p2p.case_facts`
UNION ALL
SELECT 'K08', case_id, created_month, flow, item_type, company, vendor, cancellation
FROM `p2p.case_facts`
UNION ALL
SELECT 'K09', case_id, created_month, flow, item_type, company, vendor, 1 - rework
FROM `p2p.case_facts`
UNION ALL
SELECT 'K10', case_id, created_month, flow, item_type, company, vendor, out_of_policy
FROM `p2p.case_facts`;
