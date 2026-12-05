from collections import defaultdict
from decimal import Decimal

from domain.catalog import exclusions
from domain.lexical import matched_concepts, occurs, units


def score(brief, courses, approved_aliases):
    source_aliases = [entry for entry in approved_aliases if entry["locale"] == brief["locale"]]
    concepts = matched_concepts(brief["search_text"], source_aliases)
    by_locale = defaultdict(list)
    for alias in approved_aliases:
        if alias["concept"] in concepts:
            by_locale[alias["locale"]].append((alias["concept"], alias["phrase"], units(alias["phrase"])))

    matches = []
    for course in courses:
        title, overview = units(course["title"]), units(course["overview"])
        evidence = {}
        for concept, label, phrase in by_locale[course["locale"]]:
            title_hit = occurs(title, phrase)
            weight = 3 if title_hit else 1 if occurs(overview, phrase) else 0
            if weight and (concept not in evidence or weight > evidence[concept]["weight"]):
                evidence[concept] = {
                    "source": concepts[concept], "translation": label,
                    "field": "title" if title_hit else "overview", "weight": weight,
                }
        # Same-locale titles can also match exact words outside the glossary.
        if not evidence and course["locale"] == brief["locale"]:
            query = units(brief["search_text"])
            if occurs(title, query):
                evidence["literal"] = {
                    "source": brief["search_text"], "field": "title", "weight": 1,
                }
        if evidence:
            denominator = 3 * max(len(concepts), 1)
            relevance = Decimal(sum(x["weight"] for x in evidence.values())) / Decimal(denominator)
            matches.append({
                "course_code": course["code"], "score": relevance.quantize(Decimal("0.001")),
                "evidence": evidence, "exclusions": exclusions(course, brief),
            })
    return sorted(matches, key=lambda row: (bool(row["exclusions"]), -row["score"], row["course_code"]))
