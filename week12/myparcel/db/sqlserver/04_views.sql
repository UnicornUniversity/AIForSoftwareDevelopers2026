-- Read-only reporting views consumed by the MyParcel MCP server.
-- All aggregates are computed here in SQL so the LLM only narrates numbers.
USE MyParcelOps;
GO

CREATE OR ALTER VIEW ops.v_offer_free_capacity AS
SELECT
    o.id AS offer_id,
    o.carrier_id,
    c.name AS carrier_name,
    c.status AS carrier_status,
    o.origin,
    o.destination,
    o.available_from,
    o.available_to,
    o.capacity_m3,
    o.rate_eur_per_m3,
    o.lead_time_days,
    o.groupage,
    o.status AS offer_status,
    CAST(ISNULL(ca.committed_m3, 0) AS DECIMAL(10, 2)) AS committed_m3,
    CAST(o.capacity_m3 - ISNULL(ca.committed_m3, 0) AS DECIMAL(10, 2)) AS free_m3
FROM ops.capacity_offers o
JOIN ops.carriers c ON c.id = o.carrier_id
LEFT JOIN (
    SELECT a.offer_id, SUM(s.volume_m3) AS committed_m3
    FROM ops.assignments a
    JOIN ops.shipments s ON s.id = a.shipment_id
    WHERE a.status = 'ACTIVE'
    GROUP BY a.offer_id
) ca ON ca.offer_id = o.id
WHERE o.status = 'ACTIVE';
GO

CREATE OR ALTER VIEW ops.v_capacity_gaps AS
WITH demand AS (
    SELECT
        UPPER(LTRIM(RTRIM(origin))) AS origin_key,
        UPPER(LTRIM(RTRIM(destination))) AS destination_key,
        MIN(origin) AS origin,
        MIN(destination) AS destination,
        CAST(SUM(volume_m3) AS DECIMAL(10, 2)) AS demand_m3,
        COUNT(*) AS open_shipments,
        STRING_AGG(CAST(id AS NVARCHAR(MAX)), N',') WITHIN GROUP (ORDER BY id) AS shipment_ids
    FROM ops.shipments
    WHERE status IN ('REQUESTED', 'MATCHED')
    GROUP BY UPPER(LTRIM(RTRIM(origin))), UPPER(LTRIM(RTRIM(destination)))
),
supply AS (
    SELECT
        UPPER(LTRIM(RTRIM(origin))) AS origin_key,
        UPPER(LTRIM(RTRIM(destination))) AS destination_key,
        CAST(SUM(free_m3) AS DECIMAL(10, 2)) AS free_supply_m3
    FROM ops.v_offer_free_capacity
    WHERE carrier_status = 'ACTIVE' AND free_m3 > 0
    GROUP BY UPPER(LTRIM(RTRIM(origin))), UPPER(LTRIM(RTRIM(destination)))
)
SELECT
    d.origin,
    d.destination,
    d.demand_m3,
    CAST(ISNULL(sp.free_supply_m3, 0) AS DECIMAL(10, 2)) AS free_supply_m3,
    CAST(d.demand_m3 - ISNULL(sp.free_supply_m3, 0) AS DECIMAL(10, 2)) AS shortfall_m3,
    d.open_shipments,
    d.shipment_ids,
    CASE
        WHEN ISNULL(sp.free_supply_m3, 0) = 0 THEN N'NO_ACTIVE_OFFER'
        ELSE N'INSUFFICIENT_CAPACITY'
    END AS reason_code
FROM demand d
LEFT JOIN supply sp
    ON sp.origin_key = d.origin_key
   AND sp.destination_key = d.destination_key
WHERE d.demand_m3 > ISNULL(sp.free_supply_m3, 0);
GO

CREATE OR ALTER VIEW ops.v_pending_actions AS
WITH settings AS (
    SELECT CAST(value AS DATE) AS demo_date
    FROM ops.settings
    WHERE [key] = N'demo_date'
)
SELECT
    N'UNMATCHED_SHIPMENT' AS action_type,
    s.id AS entity_id,
    CONCAT(s.origin, N' -> ', s.destination, N' (', CAST(s.volume_m3 AS NVARCHAR(20)), N' m3)') AS title,
    N'NO_COMPATIBLE_OFFER' AS reason_code,
    CONCAT(N'Pickup ', CONVERT(NVARCHAR(10), s.pickup_date, 23), N'; status ', s.status) AS detail,
    s.pickup_date AS due_date
FROM ops.shipments s
WHERE s.status = 'REQUESTED'
  AND NOT EXISTS (
      SELECT 1
      FROM ops.v_offer_free_capacity o
      WHERE o.carrier_status = 'ACTIVE'
        AND o.free_m3 >= s.volume_m3
        AND UPPER(LTRIM(RTRIM(o.origin))) = UPPER(LTRIM(RTRIM(s.origin)))
        AND UPPER(LTRIM(RTRIM(o.destination))) = UPPER(LTRIM(RTRIM(s.destination)))
        AND o.available_from <= s.pickup_date
        AND s.pickup_date <= o.available_to
  )
UNION ALL
SELECT
    N'OUTREACH_APPROVAL',
    l.id,
    l.carrier_name,
    N'OUTREACH_AWAITING_APPROVAL',
    ISNULL(l.next_action, N'Approve or reject the outreach draft.'),
    CAST(NULL AS DATE)
FROM ops.partner_leads l
WHERE l.status = 'AWAITING_APPROVAL'
UNION ALL
SELECT
    N'PARTNER_REPLY',
    l.id,
    l.carrier_name,
    N'REPLY_NEEDS_DECISION',
    CONCAT(N'Reply intent: ', ISNULL(l.last_reply_intent, N'UNKNOWN')),
    CAST(NULL AS DATE)
FROM ops.partner_leads l
WHERE l.status = 'REPLIED'
  AND l.last_reply_intent IN (N'INTERESTED', N'COUNTEROFFER')
UNION ALL
SELECT
    N'OFFER_EXPIRING',
    v.offer_id,
    CONCAT(v.carrier_name, N': ', v.origin, N' -> ', v.destination),
    N'OFFER_EXPIRING_SOON',
    CONCAT(
        N'Free ', CAST(v.free_m3 AS NVARCHAR(20)), N' m3; rate ',
        ISNULL(CAST(v.rate_eur_per_m3 AS NVARCHAR(20)), N'n/a')
    ),
    v.available_to
FROM ops.v_offer_free_capacity v
CROSS JOIN settings st
WHERE v.carrier_status = 'ACTIVE'
  AND v.free_m3 > 0
  AND v.available_to >= st.demo_date
  AND v.available_to <= DATEADD(day, 3, st.demo_date);
GO
