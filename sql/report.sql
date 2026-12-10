-- A closed SLA rate should not use open tickets in the denominator.
SELECT queue, priority,
    COUNT(*) AS tickets,
    SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_tickets,
    SUM(CASE WHEN sla_state = 'at_risk' THEN 1 ELSE 0 END) AS open_at_risk,
    SUM(CASE WHEN status = 'open' AND sla_state = 'breached' THEN 1 ELSE 0 END)
        AS open_breaches,
    SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) AS closed_tickets,
    SUM(CASE WHEN status = 'closed' AND sla_state = 'breached' THEN 1 ELSE 0 END)
        AS closed_breaches,
    ROUND(
        100.0 * SUM(CASE WHEN status = 'closed' AND sla_state = 'within_sla'
                         THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END), 0),
        2
    ) AS closed_sla_pct
FROM ticket_sla
GROUP BY queue, priority
ORDER BY open_breaches DESC, open_at_risk DESC, queue, priority;
