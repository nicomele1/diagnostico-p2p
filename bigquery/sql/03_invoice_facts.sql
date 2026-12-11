-- One row per registered invoice (Record Invoice Receipt event).
-- Payment = first Clear Invoice of the same item after the registration (the log does not link
-- invoices to payments). The primary cause of a late invoice is taken from the events of the item
-- between registration and payment (or the end of the log), in this order of precedence:
-- unpaid, invoice cancelled, price/quantity change, waiting for goods receipt, manual unblock,
-- automatic (batch) unblock, other activity, and finally passive waiting: no event at all between
-- registration and payment, which points at payment terms or payment-run timing.
CREATE OR REPLACE VIEW `p2p.invoice_facts` AS
WITH e AS (
    SELECT * FROM `p2p.events_clean` WHERE is_anomaly = 0
),
seq AS (
    SELECT
        e.*,
        MIN(CASE WHEN activity IN ('Clear Invoice') THEN ts END) OVER (
            PARTITION BY case_id ORDER BY ts, event_index
            ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING
        ) AS next_payment_ts
    FROM e
),
inv AS (
    SELECT
        case_id,
        event_index AS invoice_event_index,
        ts AS registered_ts,
        next_payment_ts AS paid_ts,
        flow, item_type, company, vendor, spend_area
    FROM seq
    WHERE activity IN ('Record Invoice Receipt')
),
window_flags AS (
    -- Events of the same item inside the invoice's open window.
    SELECT
        inv.case_id,
        inv.invoice_event_index,
        MAX(CASE WHEN e.activity = 'Cancel Invoice Receipt' THEN 1 ELSE 0 END) AS w_cancel,
        MAX(CASE WHEN e.activity IN ('Change Price', 'Change Quantity') THEN 1 ELSE 0 END)
            AS w_change,
        MAX(CASE WHEN e.activity IN ('Record Goods Receipt') THEN 1 ELSE 0 END) AS w_gr,
        MAX(CASE WHEN e.activity IN ('Remove Payment Block') AND e.is_human = 1 THEN 1 ELSE 0 END)
            AS w_manual_unblock,
        MAX(CASE WHEN e.activity IN ('Remove Payment Block') AND e.is_batch = 1 THEN 1 ELSE 0 END)
            AS w_batch_unblock,
        COUNT(*) AS w_events
    FROM inv
    JOIN e
      ON e.case_id = inv.case_id
     AND e.ts > inv.registered_ts
     AND e.ts <= COALESCE(inv.paid_ts, TIMESTAMP_SUB(TIMESTAMP '2019-01-18', INTERVAL -1 DAY))
    GROUP BY inv.case_id, inv.invoice_event_index
),
facts AS (
    SELECT
        inv.*,
        DATE_TRUNC(DATE(inv.registered_ts), MONTH) AS registered_month,
        (TIMESTAMP_DIFF(inv.paid_ts, inv.registered_ts, SECOND) / 86400.0) AS days_to_pay,
        CASE WHEN inv.paid_ts IS NULL THEN 0 ELSE 1 END AS is_paid,
        CASE WHEN inv.registered_ts <= TIMESTAMP_SUB(TIMESTAMP '2019-01-18', INTERVAL 60 DAY)
             THEN 1 ELSE 0 END AS in_cohort,
        COALESCE(w.w_cancel, 0) AS w_cancel,
        COALESCE(w.w_change, 0) AS w_change,
        COALESCE(w.w_gr, 0) AS w_gr,
        COALESCE(w.w_manual_unblock, 0) AS w_manual_unblock,
        COALESCE(w.w_batch_unblock, 0) AS w_batch_unblock,
        -- The payment event itself falls inside the window; it does not count as activity.
        COALESCE(w.w_events, 0) - CASE WHEN inv.paid_ts IS NULL THEN 0 ELSE 1 END
            AS w_other_events
    FROM inv
    LEFT JOIN window_flags AS w
      ON w.case_id = inv.case_id AND w.invoice_event_index = inv.invoice_event_index
)
SELECT
    facts.*,
    CASE WHEN is_paid = 1 AND days_to_pay <= 60 THEN 1 ELSE 0 END
        AS within_sla,
    CASE WHEN is_paid = 1 AND days_to_pay <= 30 THEN 1 ELSE 0 END AS within_30d,
    CASE
        WHEN in_cohort = 0 OR (is_paid = 1 AND days_to_pay <= 60)
            THEN NULL
        WHEN is_paid = 0 THEN 'Pendiente de pago'
        WHEN w_cancel = 1 THEN 'Factura cancelada y registrada de nuevo'
        WHEN w_change = 1 THEN 'Cambio de precio o cantidad'
        WHEN w_gr = 1 THEN 'Espera de la recepción de mercancía'
        WHEN w_manual_unblock = 1 THEN 'Desbloqueo manual del pago'
        WHEN w_batch_unblock = 1 THEN 'Bloqueo liberado por proceso automático'
        WHEN w_other_events > 0 THEN 'Otra actividad intermedia'
        ELSE 'Espera sin actividad (plazo o corrida de pago)'
    END AS late_cause
FROM facts;
