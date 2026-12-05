"""Normalize accents and punctuation without joining separate Latin tokens."""
import re
import unicodedata

WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")


def units(text: str) -> tuple[str, ...]:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(character for character in decomposed if not unicodedata.combining(character))
    return tuple(WORD.findall(plain))


def occurs(haystack: tuple[str, ...], phrase: tuple[str, ...]) -> bool:
    length = len(phrase)
    return bool(length) and any(
        haystack[start:start + length] == phrase for start in range(len(haystack) - length + 1)
    )


def matched_concepts(query, approved_aliases):
    """Resolve longest phrases first, with no overlapping source spans."""
    words = units(query)
    dictionary = sorted(
        ((units(row["phrase"]), row["concept"], row["phrase"]) for row in approved_aliases),
        key=lambda item: (-len(item[0]), item[0]),
    )
    found = {}
    start = 0
    while start < len(words):
        match = next((entry for entry in dictionary if entry[0] and words[start:start + len(entry[0])] == entry[0]), None)
        if match is None:
            start += 1
            continue
        phrase, concept, label = match
        found.setdefault(concept, label)
        start += len(phrase)
    return found
