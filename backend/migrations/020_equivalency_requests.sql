CREATE TABLE equivalency_request (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reference text NOT NULL UNIQUE,
    home_course text NOT NULL,
    search_text text NOT NULL,
    locale text NOT NULL CHECK (locale IN ('zh','en','fr')),
    semester text NOT NULL CHECK (semester IN ('autumn','spring')),
    minimum_credits numeric(4,1) NOT NULL CHECK (minimum_credits > 0),
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','queued','review','submitted')),
    comparison_job bigint UNIQUE REFERENCES jobs(id),
    selected_course text REFERENCES partner_course(code),
    CHECK ((state = 'draft') = (comparison_job IS NULL)),
    CHECK ((state = 'submitted') = (selected_course IS NOT NULL))
);

CREATE TABLE course_match (
    request_id bigint NOT NULL REFERENCES equivalency_request(id),
    course_code text NOT NULL REFERENCES partner_course(code),
    rank integer NOT NULL CHECK (rank >= 1),
    score numeric(6,3) NOT NULL CHECK (score > 0),
    evidence jsonb NOT NULL,
    exclusions text[] NOT NULL,
    PRIMARY KEY (request_id, course_code),
    UNIQUE (request_id, rank)
);
