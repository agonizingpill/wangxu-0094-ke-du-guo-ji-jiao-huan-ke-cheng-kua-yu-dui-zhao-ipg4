-- Course-number pair adjudication and derived resolution state.
--
-- A candidate pair is derived from the catalog plus approved glossary hits; this
-- table stores the durable reviewer facts.  The graph closure is recomputed from
-- active facts whenever a judgement is inserted or withdrawn, so a withdrawal
-- never leaves stale inferred pairs behind.

CREATE TABLE course_pair_judgment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code_a text NOT NULL REFERENCES partner_course(code),
    code_b text NOT NULL REFERENCES partner_course(code),
    verdict text NOT NULL CHECK (verdict IN ('same', 'different')),
    status text NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'withdrawn', 'rejected')),
    reason text NOT NULL DEFAULT '',
    actor text NOT NULL DEFAULT '',
    idempotency_key text,
    created_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz,
    withdrawn_by text,
    withdrawal_reason text NOT NULL DEFAULT '',
    CONSTRAINT course_pair_judgment_endpoint_order CHECK (code_a < code_b)
);

-- Canonical key is always lexicographically ordered, independent of request order.
ALTER TABLE course_pair_judgment
    ADD COLUMN pair_key text GENERATED ALWAYS AS
        (code_a || '~' || code_b) STORED;

CREATE UNIQUE INDEX course_pair_judgment_active_pair_uidx
    ON course_pair_judgment(pair_key)
    WHERE status = 'active';

CREATE UNIQUE INDEX course_pair_judgment_idempotency_uidx
    ON course_pair_judgment(idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX course_pair_judgment_pair_status_idx
    ON course_pair_judgment(pair_key, status, id DESC);

CREATE TABLE course_pair_resolution (
    pair_key text PRIMARY KEY,
    code_a text NOT NULL REFERENCES partner_course(code),
    code_b text NOT NULL REFERENCES partner_course(code),
    status text NOT NULL
        CHECK (status IN ('unresolved', 'same', 'different', 'conflict')),
    inferred boolean NOT NULL DEFAULT true,
    basis_judgment_ids bigint[] NOT NULL DEFAULT '{}',
    reasons text[] NOT NULL DEFAULT '{}',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX course_pair_resolution_status_idx
    ON course_pair_resolution(status);
