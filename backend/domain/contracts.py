from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MeaningfulText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Code = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]{1,23}$")]
Locale = Literal["zh", "en", "fr"]
Semester = Literal["autumn", "spring"]
Credits = Annotated[Decimal, Field(gt=0, le=99, max_digits=3, decimal_places=1)]


class AliasDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept: Code
    locale: Locale
    phrase: MeaningfulText


class SearchBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference: Code
    home_course: MeaningfulText
    search_text: MeaningfulText
    locale: Locale
    semester: Semester
    minimum_credits: Credits


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_code: Code


class PairVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_a: Code
    course_b: Code
    verdict: Literal["same", "different"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    idempotency_key: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ] | None = None


class PairWithdrawal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class PairVerdictBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    judgments: Annotated[list[PairVerdict], Field(min_length=1, max_length=50)]
