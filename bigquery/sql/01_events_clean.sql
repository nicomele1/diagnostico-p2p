-- Events with case attributes and flags. One row per event.
-- is_human / is_batch: by user prefix, except scheduled programs (activity set scheduled_program),
-- which are automatic whoever launched them.
-- is_anomaly: timestamp before log.min_plausible_timestamp or after the end of the log; these
-- events are excluded from every time-based calculation downstream.
CREATE OR REPLACE VIEW `p2p.events_clean` AS
SELECT
    e.case_id,
    e.event_index,
    e.activity,
    e.timestamp AS ts,
    e.user AS user_name,
    -- Scheduled programs (the payment run) are automatic even when a person launched them.
    CASE WHEN STARTS_WITH(e.user, 'user_') AND e.activity NOT IN ('Clear Invoice')
         THEN 1 ELSE 0 END AS is_human,
    CASE WHEN STARTS_WITH(e.user, 'batch_') OR e.activity IN ('Clear Invoice')
         THEN 1 ELSE 0 END AS is_batch,
    CASE
        WHEN e.timestamp < TIMESTAMP '2017-01-01'
          OR e.timestamp >= TIMESTAMP_SUB(TIMESTAMP '2019-01-18', INTERVAL -1 DAY) THEN 1
        ELSE 0
    END AS is_anomaly,
    e.net_worth_eur,
    c.item_category AS flow,
    c.item_type,
    c.company,
    c.vendor,
    c.spend_area
FROM `p2p.events` AS e
JOIN `p2p.cases` AS c ON c.case_id = e.case_id;
