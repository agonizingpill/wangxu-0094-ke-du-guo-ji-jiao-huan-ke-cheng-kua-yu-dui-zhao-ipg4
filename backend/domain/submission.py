from core.errors import DomainError
from domain import briefs, catalog, match_sheet


def submit(conn, reference, code):
    brief = briefs.find(conn, reference, lock=True)
    if brief["state"] != "review":
        raise DomainError(409, "Only an open review sheet can be submitted")
    if not match_sheet.has_candidate(conn, brief["id"], code):
        raise DomainError(409, "The course is absent from this comparison sheet")
    course = catalog.course_for_submission(conn, code)
    issues = catalog.exclusions(course, brief)
    if issues:
        raise DomainError(409, ", ".join(issues))
    return conn.execute(
        "UPDATE equivalency_request SET state='submitted',selected_course=%s WHERE id=%s "
        "RETURNING reference,state,selected_course",
        (code, brief["id"]),
    ).fetchone()
