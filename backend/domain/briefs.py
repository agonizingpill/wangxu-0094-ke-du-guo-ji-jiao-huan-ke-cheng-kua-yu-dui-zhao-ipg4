from core.errors import DomainError

FIELDS = "id,reference,home_course,search_text,locale,semester,minimum_credits,state,comparison_job,selected_course"


def open_brief(conn, data):
    return conn.execute(
        "INSERT INTO equivalency_request(reference,home_course,search_text,locale,semester,minimum_credits) "
        f"VALUES (%s,%s,%s,%s,%s,%s) RETURNING {FIELDS}",
        tuple(getattr(data, name) for name in (
            "reference", "home_course", "search_text", "locale", "semester", "minimum_credits",
        )),
    ).fetchone()


def find(conn, reference, *, lock=False):
    row = conn.execute(
        f"SELECT {FIELDS} FROM equivalency_request WHERE reference=%s" + (" FOR UPDATE" if lock else ""),
        (reference,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Equivalency request not found")
    return row


def list_briefs(conn):
    return conn.execute(f"SELECT {FIELDS} FROM equivalency_request ORDER BY id DESC").fetchall()


def change_state(conn, row, expected, target):
    if row["state"] != expected:
        raise DomainError(409, f"{row['reference']} must be {expected} for this operation")
    conn.execute("UPDATE equivalency_request SET state=%s WHERE id=%s", (target, row["id"]))


def link_comparison(conn, row, job_id):
    conn.execute(
        "UPDATE equivalency_request SET state='queued',comparison_job=%s WHERE id=%s",
        (job_id, row["id"]),
    )


def require_comparable(conn, row):
    if row["state"] == "draft":
        return
    if row["state"] == "queued":
        job = conn.execute("SELECT status FROM jobs WHERE id=%s", (row["comparison_job"],)).fetchone()
        if job["status"] == "failed":
            return
    raise DomainError(409, "Comparison is active or the sheet has already been reviewed")
