from fastapi import APIRouter, Body, Depends, Query

from core.access import allow
from core.db import transaction
from domain import pair_adjudication
from domain.contracts import PairVerdict, PairVerdictBatch, PairWithdrawal

router = APIRouter(tags=["Course pair adjudication"])


@router.get("/course-pairs/recommendations")
def recommendations(
    same_school_season_only: bool = Query(False, description="Restrict candidates to one campus and semester"),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return pair_adjudication.recommendation(
            conn, same_school_season_only=same_school_season_only
        )


@router.get("/pair-recommendations")
def pair_recommendations_alias(
    same_school_season_only: bool = Query(False),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return pair_adjudication.recommendation(
            conn, same_school_season_only=same_school_season_only
        )


@router.get("/course-pairs")
def list_course_pairs(_user=Depends(allow())):
    with transaction() as conn:
        return {"pairs": pair_adjudication.list_pairs(conn)}


@router.get("/course-pairs/judgments")
def list_judgments(
    include_withdrawn: bool = Query(True),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return {"judgments": pair_adjudication.list_judgments(
            conn, include_withdrawn=include_withdrawn
        )}


@router.post("/course-pairs/judgments", status_code=201)
def submit_pair_judgment(
    body: PairVerdict,
    user=Depends(allow("admin")),
):
    with transaction() as conn:
        return pair_adjudication.submit_verdict(conn, body, user["username"])


@router.post("/pair-judgments", status_code=201)
def submit_pair_judgment_alias(
    body: PairVerdict,
    user=Depends(allow("admin")),
):
    with transaction() as conn:
        return pair_adjudication.submit_verdict(conn, body, user["username"])


@router.post("/course-pairs/judgments/batch", status_code=201)
def submit_pair_judgments_batch(
    body: PairVerdictBatch,
    user=Depends(allow("admin")),
):
    results = []
    with transaction() as conn:
        # The route uses one transaction for the whole batch.  Pair locks make
        # opposite entries in the same batch serialize; the later conflicting
        # entry raises and rolls the batch back, matching "later arrival returned".
        for item in body.judgments:
            results.append(pair_adjudication.submit_verdict(conn, item, user["username"]))
    return {"results": results, "count": len(results)}


@router.post("/course-pairs/judgments/{judgment_id}/withdraw")
def withdraw_pair_judgment(
    judgment_id: int,
    body: PairWithdrawal = Body(default_factory=PairWithdrawal),
    user=Depends(allow("admin")),
):
    with transaction() as conn:
        return pair_adjudication.withdraw_judgment(
            conn, judgment_id, user["username"], body.reason
        )


@router.post("/pair-judgments/{judgment_id}/withdraw")
def withdraw_pair_judgment_alias(
    judgment_id: int,
    body: PairWithdrawal = Body(default_factory=PairWithdrawal),
    user=Depends(allow("admin")),
):
    with transaction() as conn:
        return pair_adjudication.withdraw_judgment(
            conn, judgment_id, user["username"], body.reason
        )


@router.post("/course-pairs/recompute")
def recompute_pair_resolutions(_user=Depends(allow("admin"))):
    with transaction() as conn:
        return pair_adjudication.recompute_resolutions(conn)
