-- Long table of KPI observations: one row per (KPI, unit of measure) with a 0/1 numerator.
-- Every ratio KPI is SUM(numerator) / COUNT(*) over its rows, for any cut. The month is the one of
-- the event that starts the measurement.
{{ create('kpi_observations') }}
SELECT 'K01' AS kpi_id, case_id AS unit_id, created_month AS month, flow, item_type, company,
       vendor, cycle_ok AS numerator
FROM {{ ref('case_facts') }} WHERE in_cycle_cohort = 1
UNION ALL
SELECT 'K02', CONCAT(case_id, '#', {{ to_str(invoice_event_index) }}), registered_month, flow,
       item_type, company, vendor, within_sla
FROM {{ ref('invoice_facts') }} WHERE in_cohort = 1
UNION ALL
SELECT 'K04', case_id, first_invoice_month, flow, item_type, company, vendor, 1 - human_ap
FROM {{ ref('case_facts') }} WHERE has_invoice = 1
UNION ALL
SELECT 'K05', case_id, first_invoice_month, flow, item_type, company, vendor,
       1 - human_ap_after_registration
FROM {{ ref('case_facts') }} WHERE has_invoice = 1
UNION ALL
SELECT 'K06', case_id, created_month, flow, item_type, company, vendor, price_qty_change
FROM {{ ref('case_facts') }}
UNION ALL
SELECT 'K07', case_id, created_month, flow, item_type, company, vendor, manual_unblock
FROM {{ ref('case_facts') }}
UNION ALL
SELECT 'K08', case_id, created_month, flow, item_type, company, vendor, cancellation
FROM {{ ref('case_facts') }}
UNION ALL
SELECT 'K09', case_id, created_month, flow, item_type, company, vendor, 1 - rework
FROM {{ ref('case_facts') }}
UNION ALL
SELECT 'K10', case_id, created_month, flow, item_type, company, vendor, out_of_policy
FROM {{ ref('case_facts') }};
