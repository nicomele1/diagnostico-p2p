-- Events with case attributes and flags. One row per event.
-- is_human / is_batch: by user prefix, except scheduled programs (activity set scheduled_program),
-- which are automatic whoever launched them.
-- is_anomaly: timestamp before log.min_plausible_timestamp or after the end of the log; these
-- events are excluded from every time-based calculation downstream.
{{ create('events_clean') }}
SELECT
    e.case_id,
    e.event_index,
    e.activity,
    e.timestamp AS ts,
    e.user AS user_name,
    -- Scheduled programs (the payment run) are automatic even when a person launched them.
    CASE WHEN STARTS_WITH(e.user, 'user_') AND e.activity NOT IN {{ in_set('scheduled_program') }}
         THEN 1 ELSE 0 END AS is_human,
    CASE WHEN STARTS_WITH(e.user, 'batch_') OR e.activity IN {{ in_set('scheduled_program') }}
         THEN 1 ELSE 0 END AS is_batch,
    CASE
        WHEN e.timestamp < {{ ts('log.min_plausible_timestamp') }}
          OR e.timestamp >= {{ ts_minus_days('log.end_of_log', -1) }} THEN 1
        ELSE 0
    END AS is_anomaly,
    e.net_worth_eur,
    c.item_category AS flow,
    c.item_type,
    c.company,
    c.vendor,
    c.spend_area
FROM {{ ref('events') }} AS e
JOIN {{ ref('cases') }} AS c ON c.case_id = e.case_id;
