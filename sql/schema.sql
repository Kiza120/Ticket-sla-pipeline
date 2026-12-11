CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    queue TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    status TEXT NOT NULL CHECK (status IN ('open', 'closed')),
    elapsed_minutes INTEGER NOT NULL CHECK (elapsed_minutes >= 0)
);

-- Populated from effective rules (defaults or CLI configuration) before load.
CREATE TABLE sla_rules (
    priority TEXT PRIMARY KEY NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    target_minutes INTEGER NOT NULL CHECK (target_minutes BETWEEN 1 AND 525600),
    warning_percent INTEGER NOT NULL CHECK (warning_percent BETWEEN 1 AND 100)
);

CREATE VIEW ticket_sla AS
SELECT tickets.*, rules.target_minutes,
    CASE
        WHEN elapsed_minutes > rules.target_minutes THEN 'breached'
        WHEN status = 'open' AND elapsed_minutes * 100
            >= rules.target_minutes * rules.warning_percent THEN 'at_risk'
        ELSE 'within_sla'
    END AS sla_state
FROM tickets
JOIN sla_rules AS rules USING (priority);
