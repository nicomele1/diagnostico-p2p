-- One row per purchase item (case) with the timestamps and 0/1 flags every item-level KPI needs.
-- Built only from events with plausible timestamps.
CREATE OR REPLACE VIEW `p2p.case_facts` AS
WITH e AS (
    SELECT * FROM `p2p.events_clean` WHERE is_anomaly = 0
),
agg AS (
    SELECT
        case_id,
        MAX(flow) AS flow,
        MAX(item_type) AS item_type,
        MAX(company) AS company,
        MAX(vendor) AS vendor,
        MAX(spend_area) AS spend_area,
        MIN(CASE WHEN activity IN ('Create Purchase Order Item') THEN ts END) AS created_ts,
        MIN(CASE WHEN activity IN ('Record Invoice Receipt') THEN ts END) AS first_invoice_ts,
        MIN(CASE WHEN activity IN ('Clear Invoice') THEN ts END) AS first_payment_ts,
        MIN(CASE WHEN activity IN ('Record Goods Receipt') THEN ts END) AS first_gr_ts,
        MIN(CASE WHEN activity = 'Vendor creates invoice' THEN ts END) AS first_vendor_invoice_ts,
        COUNT(*) AS n_events,
        SUM(is_human) AS n_human_events,
        MAX(CASE WHEN activity IN ('Record Invoice Receipt') THEN 1 ELSE 0 END) AS has_invoice,
        MAX(CASE WHEN activity IN ('Clear Invoice') THEN 1 ELSE 0 END) AS has_payment,
        MAX(CASE WHEN activity IN ('Record Goods Receipt') THEN 1 ELSE 0 END) AS has_gr,
        MAX(CASE WHEN is_human = 1 AND activity IN ('Record Invoice Receipt', 'Remove Payment Block', 'Set Payment Block', 'Clear Invoice', 'Change Price', 'Change Quantity', 'Cancel Invoice Receipt', 'Record Subsequent Invoice', 'Cancel Subsequent Invoice') THEN 1 ELSE 0 END)
            AS human_ap,
        MAX(CASE WHEN is_human = 1 AND activity IN ('Record Invoice Receipt', 'Remove Payment Block', 'Set Payment Block', 'Clear Invoice', 'Change Price', 'Change Quantity', 'Cancel Invoice Receipt', 'Record Subsequent Invoice', 'Cancel Subsequent Invoice')
                  AND activity NOT IN ('Record Invoice Receipt') THEN 1 ELSE 0 END)
            AS human_ap_after_registration,
        MAX(CASE WHEN activity IN ('Change Price', 'Change Quantity') THEN 1 ELSE 0 END)
            AS price_qty_change,
        MAX(CASE WHEN activity IN ('Remove Payment Block') AND is_human = 1 THEN 1 ELSE 0 END)
            AS manual_unblock,
        MAX(CASE WHEN activity IN ('Remove Payment Block') THEN 1 ELSE 0 END) AS any_unblock,
        MAX(CASE WHEN activity IN ('Cancel Invoice Receipt', 'Cancel Goods Receipt', 'Cancel Subsequent Invoice', 'Delete Purchase Order Item') THEN 1 ELSE 0 END) AS cancellation,
        MAX(CASE WHEN activity IN ('Change Price', 'Change Quantity', 'Change Currency', 'Change payment term', 'Change Delivery Indicator', 'Cancel Invoice Receipt', 'Cancel Goods Receipt', 'Cancel Subsequent Invoice', 'Delete Purchase Order Item', 'Reactivate Purchase Order Item', 'Block Purchase Order Item', 'Set Payment Block') THEN 1 ELSE 0 END) AS rework
    FROM e
    GROUP BY case_id
),
flags AS (
    SELECT
        agg.*,
        DATE_TRUNC(DATE(created_ts), MONTH) AS created_month,
        DATE_TRUNC(DATE(first_invoice_ts), MONTH) AS first_invoice_month,
        (TIMESTAMP_DIFF(first_payment_ts, created_ts, SECOND) / 86400.0) AS cycle_days,
        CASE flow WHEN '3-way match, invoice before GR' THEN 100 WHEN '3-way match, invoice after GR' THEN 100 WHEN '2-way match' THEN 30 END AS cycle_target_days,
        -- R1: vendor invoice dated before the purchase item was created (after-the-fact PO).
        CASE WHEN first_vendor_invoice_ts < created_ts THEN 1 ELSE 0 END AS r1_invoice_before_po,
        -- R2: invoice registered before the purchase item was created.
        CASE WHEN first_invoice_ts < created_ts THEN 1 ELSE 0 END AS r2_registered_before_po,
        -- R3: paid without any goods receipt in a 3-way flow.
        CASE WHEN STARTS_WITH(flow, '3-way') AND has_payment = 1 AND has_gr = 0 THEN 1 ELSE 0 END
            AS r3_paid_without_gr,
        -- R4: GR-based flow with the invoice registered before the first goods receipt.
        CASE WHEN flow = '3-way match, invoice after GR'
                  AND (first_invoice_ts < first_gr_ts OR (has_invoice = 1 AND has_gr = 0))
             THEN 1 ELSE 0 END AS r4_invoice_before_gr
    FROM agg
)
SELECT
    flags.*,
    CASE WHEN r1_invoice_before_po + r2_registered_before_po + r3_paid_without_gr
              + r4_invoice_before_gr > 0 THEN 1 ELSE 0 END AS out_of_policy,
    -- Mature cohort for K01: invoiced flows, observable for the whole cycle target.
    CASE WHEN cycle_target_days IS NOT NULL
              AND created_ts <= TIMESTAMP_SUB(TIMESTAMP '2019-01-18', INTERVAL cycle_target_days DAY)
         THEN 1 ELSE 0 END AS in_cycle_cohort,
    CASE WHEN first_payment_ts IS NOT NULL AND cycle_days <= cycle_target_days THEN 1 ELSE 0 END
        AS cycle_ok
FROM flags;
