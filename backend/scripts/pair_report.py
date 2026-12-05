"""Print the offline course-pair recommendation for the seeded demo catalog.

Usage from ``backend/``:

    python -m scripts.pair_report

It uses the same lexical concept matching as the comparison worker and the
prospective EX-27 review sheet, so it can run without PostgreSQL/Redis.
"""

import json
from decimal import Decimal

from domain.pair_graph import recommend, prospective_review_sheets
from domain.seed import ALIASES, COURSES

COURSE_COLUMNS = (
    "code", "title", "overview", "locale", "credits", "semester", "campus",
    "exchange_open",
)


def seed_context():
    aliases = [
        {"concept": concept, "locale": locale, "phrase": phrase}
        for concept, locale, phrase, status in ALIASES
        if status == "approved"
    ]
    courses = [dict(zip(COURSE_COLUMNS, course)) for course in COURSES]
    brief = {
        "reference": "EX-27",
        "home_course": "流域水文",
        "search_text": "水文 模拟",
        "locale": "zh",
        "semester": "autumn",
        "minimum_credits": Decimal("5"),
    }
    sheets = prospective_review_sheets(brief, courses, aliases)
    return courses, aliases, sheets, brief


def main() -> None:
    courses, aliases, sheets, brief = seed_context()
    result = recommend(courses, aliases, sheets)
    result["brief"] = {
        key: (str(value) if isinstance(value, Decimal) else value)
        for key, value in brief.items()
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
