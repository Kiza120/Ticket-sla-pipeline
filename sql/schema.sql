CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    queue TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    status TEXT NOT NULL CHECK (status IN ('open', 'closed')),
    elapsed_minutes INTEGER NOT NULL CHECK (elapsed_minutes >= 0)
);

CREATE VIEW ticket_sla AS
WITH with_targets AS (
    SELECT *,
        CASE priority
            WHEN 'P1' THEN 60
            WHEN 'P2' THEN 240
            WHEN 'P3' THEN 1440
            WHEN 'P4' THEN 2880
        END AS target_minutes
    FROM tickets
)
SELECT *,
    CASE
        WHEN elapsed_minutes > target_minutes THEN 'breached'
        WHEN status = 'open' AND elapsed_minutes * 5 >= target_minutes * 4
            THEN 'at_risk'
        ELSE 'within_sla'
    END AS sla_state
FROM with_targets;
