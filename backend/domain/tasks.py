from core.errors import DomainError
from domain import briefs, catalog, glossary, match_sheet, ranking


def run(conn, kind, payload):
    if kind != "compare_courses":
        raise DomainError(422, "Unknown course job")
    brief = briefs.find(conn, payload["reference"], lock=True)
    briefs.change_state(conn, brief, "queued", "review")
    matches = ranking.score(brief, catalog.list_courses(conn), glossary.approved(conn))
    match_sheet.save(conn, brief["id"], matches)
    return {
        "reference": brief["reference"], "matches": len(matches),
        "eligible": sum(not match["exclusions"] for match in matches),
    }
