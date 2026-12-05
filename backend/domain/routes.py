from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain import briefs, catalog, glossary, match_sheet, submission
from domain.contracts import AliasDraft, SearchBrief, Submission

router = APIRouter(tags=["Exchange equivalency"])


@router.get("/catalog")
def courses(_user=Depends(allow())):
    with transaction() as conn:
        return catalog.list_courses(conn)


@router.get("/glossary")
def aliases(_user=Depends(allow())):
    with transaction() as conn:
        return glossary.inspect(conn)


@router.post("/glossary", status_code=201)
def new_alias(body: AliasDraft, _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return glossary.propose(conn, body)


@router.post("/glossary/{alias_id}/approve")
def accept_alias(alias_id: int, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return glossary.approve(conn, alias_id)


@router.get("/equivalencies")
def requests(_user=Depends(allow())):
    with transaction() as conn:
        return briefs.list_briefs(conn)


@router.post("/equivalencies", status_code=201)
def request(body: SearchBrief, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return briefs.open_brief(conn, body)


@router.get("/equivalencies/{reference}")
def detail(reference: str, _user=Depends(allow())):
    with transaction() as conn:
        row = briefs.find(conn, reference)
        return {"brief": row, "courses": match_sheet.for_review(conn, row["id"])}


@router.post("/equivalencies/{reference}/compare", status_code=202)
def compare(reference: str, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        row = briefs.find(conn, reference, lock=True)
        briefs.require_comparable(conn, row)
        job = enqueue(conn, "compare_courses", {"reference": reference})
        briefs.link_comparison(conn, row, job["id"])
        return job


@router.post("/equivalencies/{reference}/submit")
def submit(reference: str, body: Submission, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return submission.submit(conn, reference, body.course_code)
