-- Severity comes first. Within a priority, a negative balance (already
-- breached) sorts before zero (due now) and the smallest positive balances.
SELECT ticket_id, queue, priority, sla_state,
       elapsed_minutes AS measured_minutes, target_minutes,
       target_minutes - elapsed_minutes AS remaining_minutes
FROM ticket_sla
WHERE status = 'open' AND sla_state IN ('breached', 'at_risk')
ORDER BY priority, remaining_minutes, ticket_id;
