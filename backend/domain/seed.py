from domain.lexical import units

CONCEPTS = [("HYDRO", "水文"), ("SIM", "模拟"), ("SURVEY", "地形测绘")]
ALIASES = [
    ("HYDRO", "zh", "水文", "approved"), ("HYDRO", "en", "hydrology", "approved"),
    ("HYDRO", "fr", "hydrologie", "approved"), ("HYDRO", "zh", "水文模型", "draft"),
    ("SIM", "zh", "模拟", "approved"), ("SIM", "en", "simulation", "approved"),
    ("SIM", "fr", "modélisation", "approved"),
    ("SURVEY", "zh", "地形测绘", "approved"), ("SURVEY", "en", "land surveying", "approved"),
    ("SURVEY", "fr", "arpentage", "approved"),
]
COURSES = [
    ("FR-208", "Hydrologie et modélisation", "Bassin versant, débit et bilan d’eau.", "fr", 6, "autumn", "Hauterive", True),
    ("EN-108", "Hydrology field lab", "Water sampling with simulation exercises.", "en", 3, "autumn", "Westmere", True),
    ("EN-311", "Hydrology simulation", "Seasonal run-off analysis.", "en", 6, "spring", "Westmere", True),
    ("FR-312", "Modélisation en hydrologie", "European catchment design.", "fr", 6, "autumn", "Hauterive", False),
    ("EN-240", "Land surveying", "Practice with elevation and positioning.", "en", 5, "autumn", "Westmere", True),
]


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO glossary_concept VALUES (%s,%s) ON CONFLICT DO NOTHING", CONCEPTS
        )
        cursor.executemany(
            "INSERT INTO glossary_alias(concept,locale,phrase,normalized,status) VALUES(%s,%s,%s,%s,%s) "
            "ON CONFLICT(locale,normalized) DO NOTHING",
            [(concept, locale, phrase, " ".join(units(phrase)), state) for concept, locale, phrase, state in ALIASES],
        )
        cursor.executemany(
            "INSERT INTO partner_course VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            COURSES,
        )
    conn.execute(
        "INSERT INTO equivalency_request(reference,home_course,search_text,locale,semester,minimum_credits) "
        "VALUES ('EX-27','流域水文','水文 模拟','zh','autumn',5) ON CONFLICT DO NOTHING"
    )
