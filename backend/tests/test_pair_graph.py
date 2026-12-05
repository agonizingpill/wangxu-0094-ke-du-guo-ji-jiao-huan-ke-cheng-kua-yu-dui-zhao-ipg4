"""Pure-logic tests for pair discovery, impact floors, propagation and withdrawal."""

from decimal import Decimal
from itertools import combinations

from domain import seed as seed_data
from domain.pair_graph import (
    DIFFERENT,
    SAME,
    UNRESOLVED,
    build_candidates,
    count_sheets_for_pairs,
    dominates,
    probe_verdict,
    recommend,
    resolve_graph,
    prospective_review_sheets,
)


def seed_inputs():
    aliases = [
        {"concept": concept, "locale": locale, "phrase": phrase}
        for concept, locale, phrase, status in seed_data.ALIASES
        if status == "approved"
    ]
    columns = ("code", "title", "overview", "locale", "credits", "semester", "campus", "exchange_open")
    courses = [dict(zip(columns, course)) for course in seed_data.COURSES]
    brief = {
        "reference": "EX-27",
        "home_course": "流域水文",
        "search_text": "水文 模拟",
        "locale": "zh",
        "semester": "autumn",
        "minimum_credits": Decimal("5"),
    }
    sheets = prospective_review_sheets(brief, courses, aliases)
    return courses, aliases, sheets


def test_seed_catalog_has_six_unresolved_concept_pairs_and_ex27_contains_all():
    courses, aliases, sheets = seed_inputs()
    result = recommend(courses, aliases, sheets)

    assert result["context"] == {
        "candidate_pairs": 6,
        "unresolved_pairs": 6,
        "pending_sheets": 1,
        "active_judgments": 0,
        "same_school_season_only": False,
        "selection_rule": result["context"]["selection_rule"],
    }
    keys = {candidate["key"] for candidate in result["candidates"]}
    assert keys == {
        "EN-108~EN-311",
        "EN-108~FR-208",
        "EN-108~FR-312",
        "EN-311~FR-208",
        "EN-311~FR-312",
        "FR-208~FR-312",
    }
    # The only pair sharing campus and semester in the seed is the near-duplicate
    # Hauterive autumn French pair; the stable dominance tie keeps it first.
    selected = result["selected"]
    assert selected["key"] == "FR-208~FR-312"
    assert selected["same_campus"] is True
    assert selected["same_semester"] is True
    assert selected["floor"] == {"pairs": 1, "sheets": 1}
    assert result["switch_trace"] == []


def test_both_trial_verdicts_clear_one_pair_and_one_sheet_for_seed_pair():
    courses, aliases, sheets = seed_inputs()
    result = recommend(courses, aliases, sheets)
    selected = result["selected"]

    for verdict in (SAME, DIFFERENT):
        probe = selected["probe"][verdict]
        assert probe["cleared_pairs"] == 1
        assert probe["new_pairs"] == ["FR-208~FR-312"]
        assert probe["sheets_with_new_pair"] == 1
        assert probe["sheets_with_selected_pair"] == 1
        assert probe["conflicts"] == []

    sheet = sheets[0]
    assert {"FR-208", "FR-312"} <= set(sheet["matches"][i]["course_code"] for i in range(4))


def test_dominance_rule_uses_both_floor_metrics():
    first = {"key": "P1", "floor": {"pairs": 1, "sheets": 1}}
    better_pairs = {"key": "P2", "floor": {"pairs": 2, "sheets": 1}}
    better_sheets = {"key": "P3", "floor": {"pairs": 1, "sheets": 2}}
    dominates_both = {"key": "P4", "floor": {"pairs": 2, "sheets": 2}}

    assert dominates(better_pairs, first)
    assert dominates(better_sheets, first)
    assert dominates(dominates_both, first)
    assert not dominates(first, better_pairs)
    assert not dominates(better_pairs, better_sheets)  # trade-off, no switch
    assert dominates(dominates_both, better_pairs)
    assert dominates(dominates_both, better_sheets)


def candidate(a, b, concepts=("X",)):
    return {
        "key": f"{a}~{b}" if a < b else f"{b}~{a}",
        "code_a": min(a, b),
        "code_b": max(a, b),
        "shared_concepts": list(concepts),
    }


def four_course_candidates():
    codes = ["A", "B", "C", "D"]
    return [candidate(a, b) for a, b in combinations(codes, 2)]


def judgment(jid, a, b, verdict):
    return {"id": jid, "code_a": min(a, b), "code_b": max(a, b), "verdict": verdict, "status": "active"}


def test_same_judgement_chains_and_merges_whole_groups():
    candidates = [candidate("A", "C"), candidate("A", "D"), candidate("B", "C"), candidate("B", "D")]
    judgments = [judgment(1, "A", "B", SAME), judgment(2, "C", "D", SAME)]
    chosen = candidate("A", "C")
    same_probe = probe_verdict(chosen, candidates, [], judgments, SAME)

    assert same_probe["cleared_pairs"] == 4
    assert set(same_probe["new_pairs"]) == {"A~C", "A~D", "B~C", "B~D"}

    resolutions = resolve_graph(candidates, [*judgments, judgment(9, "A", "C", SAME)])
    assert all(row["status"] == SAME for row in resolutions.values())
    assert resolutions["B~D"]["inferred"] is True


def test_different_judgement_applies_to_entire_groups():
    candidates = [candidate("A", "C"), candidate("A", "D"), candidate("B", "C"), candidate("B", "D")]
    judgments = [judgment(1, "A", "B", SAME), judgment(2, "C", "D", SAME)]
    diff_probe = probe_verdict(candidate("A", "C"), candidates, [], judgments, DIFFERENT)

    assert diff_probe["cleared_pairs"] == 4
    assert set(diff_probe["new_pairs"]) == {"A~C", "A~D", "B~C", "B~D"}

    resolutions = resolve_graph(candidates, [*judgments, judgment(9, "A", "C", DIFFERENT)])
    assert resolutions["A~C"]["status"] == DIFFERENT
    assert resolutions["A~C"]["inferred"] is False
    assert resolutions["B~D"]["status"] == DIFFERENT
    assert resolutions["B~D"]["inferred"] is True
    assert 1 in resolutions["B~D"]["basis_judgment_ids"]
    assert 2 in resolutions["B~D"]["basis_judgment_ids"]
    assert 9 in resolutions["B~D"]["basis_judgment_ids"]


def test_withdrawal_recomputes_inferences_but_keeps_independent_basis():
    all_pairs = four_course_candidates()

    # A-B direct same and B-C bridge infer A-C as same.
    initial = resolve_graph(
        all_pairs,
        [judgment(1, "A", "B", SAME), judgment(2, "B", "C", SAME)],
    )
    assert initial["A~B"]["status"] == SAME
    assert initial["B~C"]["status"] == SAME
    assert initial["A~C"]["status"] == SAME
    assert initial["A~C"]["inferred"] is True

    # Withdraw the mistaken bridge; only the direct A-B fact remains.
    after_withdrawal = resolve_graph(all_pairs, [judgment(1, "A", "B", SAME)])
    assert after_withdrawal["A~B"]["status"] == SAME
    assert after_withdrawal["B~C"]["status"] == UNRESOLVED
    assert after_withdrawal["A~C"]["status"] == UNRESOLVED

    # An independent direct A-C recognition keeps A-C accepted after recompute.
    with_independent_basis = resolve_graph(
        all_pairs,
        [judgment(1, "A", "B", SAME), judgment(3, "A", "C", SAME)],
    )
    assert with_independent_basis["A~C"]["status"] == SAME
    assert with_independent_basis["A~C"]["basis_judgment_ids"] == [3]


def test_withdrawing_group_different_restores_cross_pairs():
    candidates = four_course_candidates()
    active = [
        judgment(1, "A", "B", SAME),
        judgment(2, "C", "D", SAME),
        judgment(3, "A", "C", DIFFERENT),
    ]
    before = resolve_graph(candidates, active)
    assert before["B~D"]["status"] == DIFFERENT

    after = resolve_graph(candidates, [active[0], active[1]])
    assert after["A~C"]["status"] == UNRESOLVED
    assert after["A~D"]["status"] == UNRESOLVED
    assert after["B~C"]["status"] == UNRESOLVED
    assert after["B~D"]["status"] == UNRESOLVED
    assert after["A~B"]["status"] == SAME
    assert after["C~D"]["status"] == SAME


def test_sheet_count_requires_whole_pair():
    sheets = [
        {"reference": "S-1", "state": "review", "matches": [{"course_code": "A"}, {"course_code": "B"}]},
        {"reference": "S-2", "state": "review", "matches": [{"course_code": "A"}, {"course_code": "C"}]},
    ]
    result = count_sheets_for_pairs([candidate("A", "B"), candidate("A", "C")], sheets)
    assert result["count"] == 2
    assert {sheet["reference"] for sheet in result["sheets"]} == {"S-1", "S-2"}

    only_ab = count_sheets_for_pairs([candidate("A", "B")], sheets)
    assert only_ab["count"] == 1
    assert only_ab["sheets"][0]["reference"] == "S-1"


def test_candidate_discovery_uses_approved_concepts_and_lexical_normalization():
    courses = [
        {"code": "FR-1", "title": "Hydrologie", "overview": "", "locale": "fr",
         "credits": Decimal("6"), "semester": "autumn", "campus": "C", "exchange_open": True},
        {"code": "EN-1", "title": "Hydrology", "overview": "", "locale": "en",
         "credits": Decimal("6"), "semester": "autumn", "campus": "C", "exchange_open": True},
        {"code": "ZH-1", "title": "地形测绘", "overview": "", "locale": "zh",
         "credits": Decimal("5"), "semester": "autumn", "campus": "C", "exchange_open": True},
    ]
    aliases = [
        {"concept": "HYDRO", "locale": "fr", "phrase": "hydrologie"},
        {"concept": "HYDRO", "locale": "en", "phrase": "hydrology"},
        {"concept": "SURVEY", "locale": "zh", "phrase": "地形测绘"},
    ]
    candidates = build_candidates(courses, aliases)
    assert [c["key"] for c in candidates] == ["EN-1~FR-1"]
    assert candidates[0]["shared_concepts"] == ["HYDRO"]
    assert candidates[0]["same_school_season"] is True
