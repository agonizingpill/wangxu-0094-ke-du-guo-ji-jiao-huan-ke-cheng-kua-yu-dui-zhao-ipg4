from core.errors import DomainError


def list_courses(conn):
    return conn.execute(
        "SELECT code,title,overview,locale,credits,semester,campus,exchange_open "
        "FROM partner_course ORDER BY campus,code"
    ).fetchall()


def course_for_submission(conn, code):
    row = conn.execute("SELECT * FROM partner_course WHERE code=%s FOR SHARE", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Partner course not found")
    return row


def exclusions(course, brief):
    issues = []
    if course["semester"] != brief["semester"]:
        issues.append("semester_mismatch")
    if course["credits"] < brief["minimum_credits"]:
        issues.append("insufficient_credits")
    if not course["exchange_open"]:
        issues.append("exchange_closed")
    return issues
