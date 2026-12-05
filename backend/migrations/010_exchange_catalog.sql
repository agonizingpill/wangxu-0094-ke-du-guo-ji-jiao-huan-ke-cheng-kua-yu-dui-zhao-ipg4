CREATE TABLE partner_course (
    code text PRIMARY KEY,
    title text NOT NULL,
    overview text NOT NULL,
    locale text NOT NULL CHECK (locale IN ('zh', 'en', 'fr')),
    credits numeric(4,1) NOT NULL CHECK (credits > 0),
    semester text NOT NULL CHECK (semester IN ('autumn', 'spring')),
    campus text NOT NULL,
    exchange_open boolean NOT NULL DEFAULT true
);

CREATE TABLE glossary_concept (
    code text PRIMARY KEY,
    label text NOT NULL UNIQUE
);

CREATE TABLE glossary_alias (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    concept text NOT NULL REFERENCES glossary_concept(code),
    locale text NOT NULL CHECK (locale IN ('zh', 'en', 'fr')),
    phrase text NOT NULL,
    normalized text NOT NULL,
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved')),
    UNIQUE (locale, normalized)
);

CREATE INDEX glossary_approved ON glossary_alias (concept, locale) WHERE status = 'approved';
