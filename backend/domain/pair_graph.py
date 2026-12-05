"""Pure course-pair discovery and adjudication-graph calculations.

The module has no database or web dependency so the recommendation rule and the
propagation semantics can be unit-tested with plain dictionaries.

A candidate pair is a canonical pair of partner courses that share at least one
approved glossary concept through a title/overview hit.  A recorded ``same``
judgement is transitive (union-find).  A recorded ``different`` judgement applies
to the whole current same-course group on each side: every pair between the two
groups becomes ``different``.  Recomputing from the active direct judgements after
a withdrawal therefore drops only inferences whose supporting basis disappeared;
closures backed by another active judgement remain.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable, Sequence

from domain.lexical import occurs, units

SAME = "same"
DIFFERENT = "different"
VERDICTS = (SAME, DIFFERENT)
UNRESOLVED = "unresolved"
CONFLICT = "conflict"


def canonical_codes(code_a: str, code_b: str) -> tuple[str, str]:
    return tuple(sorted((str(code_a), str(code_b))))  # type: ignore[return-value]


def pair_key(code_a: str, code_b: str) -> str:
    a, b = canonical_codes(code_a, code_b)
    return f"{a}~{b}"


def split_pair_key(key: str) -> tuple[str, str]:
    if "~" not in key:
        raise ValueError(f"Invalid course pair key: {key!r}")
    a, b = key.split("~", 1)
    return a, b


def course_concept_hits(course: dict[str, Any], aliases: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Return approved-concept hits for one course using the production lexer."""
    title_units = units(course["title"])
    overview_units = units(course.get("overview", "") or "")
    hits: dict[str, list[dict[str, Any]]] = {}
    for alias in aliases:
        if alias["locale"] != course["locale"]:
            continue
        phrase_units = units(alias["phrase"])
        if occurs(title_units, phrase_units):
            field, weight = "title", 3
        elif occurs(overview_units, phrase_units):
            field, weight = "overview", 1
        else:
            continue
        hits.setdefault(alias["concept"], []).append(
            {
                "concept": alias["concept"],
                "phrase": alias["phrase"],
                "locale": alias["locale"],
                "field": field,
                "weight": weight,
            }
        )
    return hits


def build_candidates(
    courses: Sequence[dict[str, Any]],
    aliases: Sequence[dict[str, Any]],
    *,
    same_school_season_only: bool = False,
) -> list[dict[str, Any]]:
    """Build deterministic unresolved-at-discovery candidate pair rows."""
    by_code = {course["code"]: course for course in courses}
    incidence = {code: set(course_concept_hits(course, aliases)) for code, course in by_code.items()}
    candidates: list[dict[str, Any]] = []
    for code_a, code_b in combinations(sorted(by_code), 2):
        shared = sorted(incidence[code_a] & incidence[code_b])
        if not shared:
            continue
        course_a = by_code[code_a]
        course_b = by_code[code_b]
        same_campus = course_a.get("campus") == course_b.get("campus")
        same_semester = course_a.get("semester") == course_b.get("semester")
        if same_school_season_only and not (same_campus and same_semester):
            continue
        candidates.append(
            {
                "key": pair_key(code_a, code_b),
                "code_a": code_a,
                "code_b": code_b,
                "shared_concepts": shared,
                "same_campus": same_campus,
                "same_semester": same_semester,
                "same_school_season": same_campus and same_semester,
                "same_locale": course_a.get("locale") == course_b.get("locale"),
                "evidence_strength": _pair_evidence_strength(
                    course_concept_hits(course_a, aliases),
                    course_concept_hits(course_b, aliases),
                    shared,
                ),
            }
        )
    return candidates


def _pair_evidence_strength(hits_a, hits_b, shared):
    total = 0
    for concept in shared:
        best_a = max((hit["weight"] for hit in hits_a.get(concept, [])), default=0)
        best_b = max((hit["weight"] for hit in hits_b.get(concept, [])), default=0)
        total += best_a + best_b
    return total


def sheet_codes(sheet: dict[str, Any]) -> list[str]:
    if "matched_codes" in sheet:
        return list(sheet["matched_codes"])
    matches = sheet.get("matches") or []
    return [match["course_code"] if isinstance(match, dict) else match for match in matches]


def count_sheets_for_pairs(pairs: Iterable[dict[str, Any] | str], sheets: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Count pending sheets containing at least one complete pair in ``pairs``."""
    normalized: list[tuple[str, str, str]] = []
    for pair in pairs:
        if isinstance(pair, str):
            a, b = split_pair_key(pair)
            key = pair_key(a, b)
        else:
            a, b = pair["code_a"], pair["code_b"]
            key = pair.get("key") or pair_key(a, b)
        normalized.append((key, a, b))

    containing: list[dict[str, Any]] = []
    for sheet in sheets:
        codes = set(sheet_codes(sheet))
        matched_pairs = [
            key for key, a, b in normalized if a in codes and b in codes
        ]
        if matched_pairs:
            containing.append(
                {
                    "reference": sheet.get("reference"),
                    "state": sheet.get("state"),
                    "pairs": sorted(set(matched_pairs)),
                }
            )
    return {"count": len(containing), "sheets": containing}


class DSU:
    def __init__(self, nodes: Iterable[str] = ()) -> None:
        self.parent: dict[str, str] = {}
        for node in nodes:
            self.add(node)

    def add(self, node: str) -> None:
        self.parent.setdefault(node, node)

    def find(self, node: str) -> str:
        self.add(node)
        root = node
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[node] != node:
            parent = self.parent[node]
            self.parent[node] = root
            node = parent
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # Deterministic root keeps output stable.
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def _judgement_endpoints(judgment: dict[str, Any]) -> tuple[str, str]:
    if judgment.get("code_a") and judgment.get("code_b"):
        return canonical_codes(judgment["code_a"], judgment["code_b"])
    return split_pair_key(judgment["pair_key"])


def resolve_graph(
    candidates: Sequence[dict[str, Any]],
    judgments: Sequence[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Derive the effective status of every candidate pair from active facts."""
    active = [judgment for judgment in judgments if judgment.get("status", "active") == "active"]
    dsu = DSU()
    same_facts: list[dict[str, Any]] = []
    different_facts: list[dict[str, Any]] = []
    direct: dict[str, dict[str, Any]] = {}

    for judgment in active:
        a, b = _judgement_endpoints(judgment)
        dsu.add(a)
        dsu.add(b)
        key = pair_key(a, b)
        verdict = judgment["verdict"]
        direct[key] = judgment
        if verdict == SAME:
            dsu.union(a, b)
            same_facts.append(judgment)
        elif verdict == DIFFERENT:
            different_facts.append(judgment)
        else:
            raise ValueError(f"Unknown pair verdict: {verdict!r}")

    resolutions: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        key = candidate["key"]
        a, b = candidate["code_a"], candidate["code_b"]
        same_basis = [
            judgment["id"] for judgment in same_facts
            if dsu.find(_judgement_endpoints(judgment)[0]) == dsu.find(a)
        ]
        same_closure = dsu.find(a) == dsu.find(b)

        different_coverage: list[dict[str, Any]] = []
        for fact in different_facts:
            fa, fb = _judgement_endpoints(fact)
            if (dsu.find(a) == dsu.find(fa) and dsu.find(b) == dsu.find(fb)) or (
                dsu.find(a) == dsu.find(fb) and dsu.find(b) == dsu.find(fa)
            ):
                different_coverage.append(fact)

        direct_fact = direct.get(key)
        status = UNRESOLVED
        inferred = True
        basis: list[Any] = []
        reasons: list[str] = []

        if same_closure:
            status = SAME
            basis = list(same_basis)
            reasons.append("same-course transitive closure")
            if direct_fact is not None and direct_fact["verdict"] == SAME:
                inferred = False
                basis = [direct_fact["id"]]
                reasons = ["direct same-course judgement"]
        elif different_coverage:
            status = DIFFERENT
            fact = different_coverage[0]
            basis = [fact["id"]]
            # Group expansion may rely on prior same-course recognitions.
            for component_code in _judgement_endpoints(fact):
                basis.extend(
                    j["id"] for j in same_facts
                    if dsu.find(_judgement_endpoints(j)[0]) == dsu.find(component_code)
                )
            basis = sorted(set(basis), key=lambda x: (isinstance(x, str), x))
            inferred = not (direct_fact is not None and direct_fact["verdict"] == DIFFERENT)
            reasons.append(
                "direct different-course judgement" if not inferred
                else "different-course judgement applied to entire same-course group"
            )

        if same_closure and different_coverage:
            status = CONFLICT
            inferred = True
            basis = sorted(set(basis + [fact["id"] for fact in different_coverage]), key=str)
            reasons = ["same-course closure conflicts with different-course group judgement"]

        if direct_fact is not None and direct_fact["verdict"] in VERDICTS and status != CONFLICT:
            # A direct fact is authoritative for its own canonical pair unless a
            # contradictory closure was detected above.
            if status == UNRESOLVED or (
                direct_fact["verdict"] == DIFFERENT and status != DIFFERENT
            ) or (direct_fact["verdict"] == SAME and status != SAME):
                status = direct_fact["verdict"]
                inferred = False
                basis = [direct_fact["id"]]
                reasons = ["direct judgement"]

        resolutions[key] = {
            "key": key,
            "code_a": a,
            "code_b": b,
            "status": status,
            "inferred": inferred,
            "basis_judgment_ids": basis,
            "reasons": reasons,
        }
    return resolutions


def probe_verdict(
    candidate: dict[str, Any],
    candidates: Sequence[dict[str, Any]],
    sheets: Sequence[dict[str, Any]],
    judgments: Sequence[dict[str, Any]],
    verdict: str,
) -> dict[str, Any]:
    """Dry-run one hypothetical verdict without persisting anything."""
    if verdict not in VERDICTS:
        raise ValueError("verdict must be 'same' or 'different'")
    baseline = resolve_graph(candidates, judgments)
    probe = {
        "id": "probe",
        "pair_key": candidate["key"],
        "code_a": candidate["code_a"],
        "code_b": candidate["code_b"],
        "verdict": verdict,
        "status": "active",
    }
    after = resolve_graph(candidates, [*judgments, probe])
    newly_resolved: list[dict[str, Any]] = []
    conflicts: list[str] = []
    for key, before in baseline.items():
        current = after[key]
        if before["status"] == UNRESOLVED and current["status"] in VERDICTS:
            newly_resolved.append(current)
        if current["status"] == CONFLICT:
            conflicts.append(key)

    pair_sheet_hits = count_sheets_for_pairs(newly_resolved, sheets)
    selected_sheet_hits = count_sheets_for_pairs([candidate], sheets)
    return {
        "verdict": verdict,
        "cleared_pairs": len(newly_resolved),
        "new_pairs": [row["key"] for row in newly_resolved],
        "sheets_with_new_pair": pair_sheet_hits["count"],
        "affected_sheets": pair_sheet_hits["sheets"],
        "sheets_with_selected_pair": selected_sheet_hits["count"],
        "selected_pair_sheets": selected_sheet_hits["sheets"],
        "conflicts": conflicts,
    }


def evaluate_candidate(
    candidate: dict[str, Any],
    candidates: Sequence[dict[str, Any]],
    sheets: Sequence[dict[str, Any]],
    judgments: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    same = probe_verdict(candidate, candidates, sheets, judgments, SAME)
    different = probe_verdict(candidate, candidates, sheets, judgments, DIFFERENT)
    return {
        **candidate,
        "floor": {
            # Conservative guarantee: whichever answer the reviewer eventually
            # gives, this many pairs/sheets are newly clarified at minimum.
            "pairs": min(same["cleared_pairs"], different["cleared_pairs"]),
            "sheets": min(same["sheets_with_new_pair"], different["sheets_with_new_pair"]),
        },
        "probe": {"same": same, "different": different},
    }


def candidate_sort_key(evaluation: dict[str, Any]) -> tuple[Any, ...]:
    return (
        0 if evaluation.get("same_school_season") else 1,
        -int(evaluation.get("evidence_strength", 0)),
        -len(evaluation.get("shared_concepts", [])),
        evaluation["key"],
    )


def dominates(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Vector dominance on the two reported floor counts."""
    lp, ls = left["floor"]["pairs"], left["floor"]["sheets"]
    rp, rs = right["floor"]["pairs"], right["floor"]["sheets"]
    return lp >= rp and ls >= rs and (lp > rp or ls > rs)


def recommend(
    courses: Sequence[dict[str, Any]],
    aliases: Sequence[dict[str, Any]],
    sheets: Sequence[dict[str, Any]] | None = None,
    judgments: Sequence[dict[str, Any]] | None = None,
    *,
    same_school_season_only: bool = False,
) -> dict[str, Any]:
    """Return all evaluated candidates and the pair selected by the switch rule."""
    sheets = list(sheets or [])
    judgments = list(judgments or [])
    candidates = build_candidates(courses, aliases, same_school_season_only=same_school_season_only)
    resolutions = resolve_graph(candidates, judgments)
    unresolved = [candidate for candidate in candidates if resolutions[candidate["key"]]["status"] == UNRESOLVED]
    evaluated = [
        evaluate_candidate(candidate, unresolved, sheets, judgments)
        for candidate in unresolved
    ]
    evaluated.sort(key=candidate_sort_key)

    selected = evaluated[0] if evaluated else None
    switch_trace: list[dict[str, Any]] = []
    for candidate in evaluated[1:]:
        if selected is not None and dominates(candidate, selected):
            switch_trace.append(
                {
                    "from": selected["key"],
                    "to": candidate["key"],
                    "from_floor": selected["floor"],
                    "to_floor": candidate["floor"],
                    "reason": "other pair is no lower on both floor metrics and higher on one",
                }
            )
            selected = candidate

    return {
        "selected": selected,
        "candidates": evaluated,
        "resolutions": resolutions,
        "context": {
            "candidate_pairs": len(candidates),
            "unresolved_pairs": len(unresolved),
            "pending_sheets": len(sheets),
            "active_judgments": sum(j.get("status", "active") == "active" for j in judgments),
            "same_school_season_only": same_school_season_only,
            "selection_rule": "sort by school/season relevance and stable key; switch to any pair dominating both floor counts",
        },
        "switch_trace": switch_trace,
    }


def prospective_review_sheets(brief: dict[str, Any], courses: Sequence[dict[str, Any]], aliases: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the sheet shape produced by the existing ranking job for a brief.

    This is used by the offline report when no PostgreSQL comparison has been run.
    """
    from domain.ranking import score

    matches = score(brief, list(courses), list(aliases))
    return [
        {
            "reference": brief.get("reference"),
            "state": "review",
            "source": "prospective-ranking",
            "matches": [{"course_code": row["course_code"]} for row in matches],
        }
    ]
