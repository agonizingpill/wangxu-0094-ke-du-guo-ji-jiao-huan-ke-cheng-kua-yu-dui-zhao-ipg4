from core.errors import DomainError
from domain.lexical import units


def inspect(conn):
    return conn.execute(
        "SELECT a.id,a.concept,c.label,a.locale,a.phrase,a.status "
        "FROM glossary_alias a JOIN glossary_concept c ON c.code=a.concept ORDER BY a.concept,a.locale,a.id"
    ).fetchall()


def propose(conn, draft):
    normalized = " ".join(units(draft.phrase))
    if not normalized:
        raise DomainError(422, "Alias needs Chinese characters or Latin words")
    return conn.execute(
        "INSERT INTO glossary_alias(concept,locale,phrase,normalized) VALUES(%s,%s,%s,%s) "
        "RETURNING id,concept,locale,phrase,status",
        (draft.concept, draft.locale, draft.phrase, normalized),
    ).fetchone()


def approve(conn, alias_id):
    item = conn.execute(
        "UPDATE glossary_alias SET status='approved' WHERE id=%s "
        "RETURNING id,concept,locale,phrase,status", (alias_id,)
    ).fetchone()
    if not item:
        raise DomainError(404, "Glossary alias not found")
    return item


def approved(conn):
    return conn.execute(
        "SELECT concept,locale,phrase FROM glossary_alias WHERE status='approved' "
        "ORDER BY concept,locale,id"
    ).fetchall()
