-- K01 companion and K03: cycle-time distribution of paid items and days from registration to
-- payment of paid invoices, by flow and in total.
{{ create('cycle_stats') }}
WITH items AS (
    SELECT flow, cycle_days FROM {{ ref('case_facts') }} WHERE first_payment_ts IS NOT NULL
    UNION ALL
    SELECT 'Total', cycle_days FROM {{ ref('case_facts') }} WHERE first_payment_ts IS NOT NULL
),
invoices AS (
    SELECT flow, days_to_pay FROM {{ ref('invoice_facts') }} WHERE is_paid = 1
    UNION ALL
    SELECT 'Total', days_to_pay FROM {{ ref('invoice_facts') }} WHERE is_paid = 1
),
i AS (
    SELECT flow, COUNT(*) AS paid_items, {{ median(cycle_days) }} AS cycle_median_days,
           {{ quantile(cycle_days, 0.9) }} AS cycle_p90_days
    FROM items GROUP BY flow
),
f AS (
    SELECT flow, COUNT(*) AS paid_invoices, {{ median(days_to_pay) }} AS pay_median_days,
           {{ quantile(days_to_pay, 0.9) }} AS pay_p90_days
    FROM invoices GROUP BY flow
)
SELECT
    COALESCE(i.flow, f.flow) AS flow,
    i.paid_items, i.cycle_median_days, i.cycle_p90_days,
    f.paid_invoices, f.pay_median_days, f.pay_p90_days
FROM i
FULL OUTER JOIN f ON f.flow = i.flow;
