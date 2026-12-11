-- Events with case attributes and flags. One row per event.
-- is_anomaly: timestamp before log.min_plausible_timestamp or after the end of the log; these
-- events are excluded from every time-based calculation downstream.
{{ create('events_clean') }}
SELECT
    e.case_id,
    e.event_index,
    e.activity,
    e.timestamp AS ts,
    e.user AS user_name,
    CASE WHEN STARTS_WITH(e.user, 'user_') THEN 1 ELSE 0 END AS is_human,
    CASE WHEN STARTS_WITH(e.user, 'batch_') THEN 1 ELSE 0 END AS is_batch,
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
