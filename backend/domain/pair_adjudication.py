"""Database-backed course-pair recommendation and adjudication workflow."""

from __future__ import annotations

from typing import Any

from core.errors import DomainError
from domain import catalog, glossary, pair_graph
from domain.contracts import PairVerdict

JUDGMENT_FIELDS = (
    "id", "pair_key", "code_a", "code_b", "verdict", "status", "reason", "actor",
    "idempotency_key", "created_at", "withdrawn_at", "withdrawn_by",
    "withdrawal_reason",
)


def load_context(conn) -> dict[str, Any]:
    courses = catalog.list_courses(conn)
    aliases = glossary.approved(conn)
    sheet_rows = conn.execute(
        """
        SELECT r.reference AS reference, r.state AS state, m.course_code AS course_code
        FROM equivalency_request r
        JOIN course_match m ON m.request_id = r.id
        WHERE r.state = 'review'
        ORDER BY r.reference, m.rank, m.course_code
        """
    ).fetchall()
    sheets_by_ref: dict[str, dict[str, Any]] = {}
    for row in sheet_rows:
        sheet = sheets_by_ref.setdefault(
            row["reference"],
            {"reference": row["reference"], "state": row["state"], "matches": []},
        )
        sheet["matches"].append({"course_code": row["course_code"]})
    judgments = conn.execute(
        f"SELECT {', '.join(JUDGMENT_FIELDS)} "
        "FROM course_pair_judgment WHERE status='active' ORDER BY id"
    ).fetchall()
    return {
        "courses": courses,
        "aliases": aliases,
        "sheets": list(sheets_by_ref.values()),
        "judgments": judgments,
    }


def recommendation(conn, *, same_school_season_only: bool = False) -> dict[str, Any]:
    context = load_context(conn)
    return pair_graph.recommend(
        context["courses"],
        context["aliases"],
        context["sheets"],
        context["judgments"],
        same_school_season_only=same_school_season_only,
    )


def list_pairs(conn) -> list[dict[str, Any]]:
    context = load_context(conn)
    result = pair_graph.recommend(
        context["courses"], context["aliases"], context["sheets"], context["judgments"]
    )
    return result["candidates"]


def list_judgments(conn, *, include_withdrawn: bool = True) -> list[dict[str, Any]]:
    status_filter = "" if include_withdrawn else "WHERE status='active'"
    return conn.execute(
        f"SELECT {', '.join(JUDGMENT_FIELDS)} FROM course_pair_judgment {status_filter} "
        "ORDER BY id DESC"
    ).fetchall()


def get_judgment(conn, judgment_id: int) -> dict[str, Any]:
    row = conn.execute(
        f"SELECT {', '.join(JUDGMENT_FIELDS)} FROM course_pair_judgment WHERE id=%s",
        (judgment_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Course pair judgement not found")
    return row


def _candidate_map(context: dict[str, Any], *, same_school_season_only: bool = False):
    candidates = pair_graph.build_candidates(
        context["courses"],
        context["aliases"],
        same_school_season_only=same_school_season_only,
    )
    return {candidate["key"]: candidate for candidate in candidates}, candidates


def recompute_resolutions(conn) -> dict[str, Any]:
    """Recompute and persist all pair resolutions from active direct facts."""
    context = load_context(conn)
    candidates = pair_graph.build_candidates(context["courses"], context["aliases"])
    resolutions = pair_graph.resolve_graph(candidates, context["judgments"])

    for key, resolution in resolutions.items():
        conn.execute(
            """
            INSERT INTO course_pair_resolution
                (pair_key, code_a, code_b, status, inferred,
                 basis_judgment_ids, reasons, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,now())
            ON CONFLICT (pair_key) DO UPDATE SET
                code_a = EXCLUDED.code_a,
                code_b = EXCLUDED.code_b,
                status = EXCLUDED.status,
                inferred = EXCLUDED.inferred,
                basis_judgment_ids = EXCLUDED.basis_judgment_ids,
                reasons = EXCLUDED.reasons,
                updated_at = now()
            """,
            (
                key,
                resolution["code_a"],
                resolution["code_b"],
                resolution["status"],
                resolution["inferred"],
                [int(value) for value in resolution["basis_judgment_ids"] if str(value).isdigit()],
                resolution["reasons"],
            ),
        )

    counts = {"unresolved": 0, "same": 0, "different": 0, "conflict": 0}
    for resolution in resolutions.values():
        counts[resolution["status"]] = counts.get(resolution["status"], 0) + 1
    return {"counts": counts, "resolutions": list(resolutions.values())}


def _lock_pair(conn, key: str) -> None:
    # Serialize concurrent submissions for one canonical pair.  The advisory lock
    # is held until the surrounding HTTP transaction commits or rolls back.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))


def submit_verdict(conn, body: PairVerdict, actor: str) -> dict[str, Any]:
    code_a, code_b = pair_graph.canonical_codes(body.course_a, body.course_b)
    key = pair_graph.pair_key(code_a, code_b)

    if body.idempotency_key:
        replay = conn.execute(
            f"SELECT {', '.join(JUDGMENT_FIELDS)} "
            "FROM course_pair_judgment WHERE idempotency_key=%s",
            (body.idempotency_key,),
        ).fetchone()
        if replay is not None:
            return {"judgment": replay, "replayed": True, "effect": None}

    context = load_context(conn)
    candidate_map, _candidates = _candidate_map(context)
    if key not in candidate_map:
        raise DomainError(
            422,
            f"Pair {key} is not an unresolved candidate sharing an approved concept",
        )

    _lock_pair(conn, key)
    existing = conn.execute(
        f"SELECT {', '.join(JUDGMENT_FIELDS)} "
        "FROM course_pair_judgment WHERE pair_key=%s AND status='active' "
        "ORDER BY id DESC LIMIT 1 FOR UPDATE",
        (key,),
    ).fetchone()

    if existing is not None:
        if existing["verdict"] == body.verdict:
            return {"judgment": existing, "replayed": True, "effect": None}
        raise DomainError(
            409,
            f"Later {body.verdict} judgement for {key} offsets active "
            f"{existing['verdict']} judgement #{existing['id']}; the later submission "
            "is returned. Withdraw the earlier judgement before correcting it.",
        )

    before_resolutions = pair_graph.resolve_graph(
        _candidate_map(context)[1], context["judgments"]
    )
    judgment = conn.execute(
        """
        INSERT INTO course_pair_judgment
            (code_a, code_b, verdict, reason, actor, idempotency_key)
        VALUES (%s,%s,%s,%s,%s,%s)
        RETURNING """ + ", ".join(JUDGMENT_FIELDS),
        (code_a, code_b, body.verdict, body.reason, actor, body.idempotency_key),
    ).fetchone()

    recomputed = recompute_resolutions(conn)
    after_by_key = {row["key"]: row for row in recomputed["resolutions"]}
    newly_cleared = []
    for candidate in _candidate_map(context)[1]:
        old = before_resolutions[candidate["key"]]["status"]
        new = after_by_key.get(candidate["key"], {}).get("status")
        if old == pair_graph.UNRESOLVED and new in pair_graph.VERDICTS:
            newly_cleared.append(candidate["key"])

    sheet_effect = pair_graph.count_sheets_for_pairs(newly_cleared, context["sheets"])
    return {
        "judgment": judgment,
        "replayed": False,
        "effect": {
            "cleared_pairs": len(newly_cleared),
            "new_pairs": newly_cleared,
            "sheets_with_whole_pair": sheet_effect["count"],
            "affected_sheets": sheet_effect["sheets"],
            "resolution_counts": recomputed["counts"],
        },
    }


def withdraw_judgment(conn, judgment_id: int, actor: str, reason: str = "") -> dict[str, Any]:
    judgment = conn.execute(
        f"SELECT {', '.join(JUDGMENT_FIELDS)} FROM course_pair_judgment WHERE id=%s FOR UPDATE",
        (judgment_id,),
    ).fetchone()
    if judgment is None:
        raise DomainError(404, "Course pair judgement not found")
    if judgment["status"] == "withdrawn":
        return {"judgment": judgment, "replayed": True, "recomputed": None}

    _lock_pair(conn, judgment["pair_key"])
    before_context = load_context(conn)
    candidates = pair_graph.build_candidates(
        before_context["courses"], before_context["aliases"]
    )
    before = pair_graph.resolve_graph(candidates, before_context["judgments"])

    updated = conn.execute(
        """
        UPDATE course_pair_judgment
        SET status='withdrawn', withdrawn_at=now(), withdrawn_by=%s,
            withdrawal_reason=%s
        WHERE id=%s
        RETURNING """ + ", ".join(JUDGMENT_FIELDS),
        (actor, reason, judgment_id),
    ).fetchone()

    recomputed = recompute_resolutions(conn)
    after = {row["key"]: row for row in recomputed["resolutions"]}
    invalidated = []
    retained = []
    for key, old_row in before.items():
        new_status = after.get(key, {}).get("status", pair_graph.UNRESOLVED)
        if old_row["status"] in pair_graph.VERDICTS and new_status == pair_graph.UNRESOLVED:
            invalidated.append(key)
        elif old_row["status"] in pair_graph.VERDICTS and new_status == old_row["status"]:
            retained.append(
                {
                    "key": key,
                    "status": new_status,
                    "basis_judgment_ids": after.get(key, {}).get("basis_judgment_ids", []),
                }
            )

    return {
        "judgment": updated,
        "replayed": False,
        "recomputed": recomputed,
        "invalidated_inferences": invalidated,
        "independently_retained": retained,
    }
