"""The answers queries on the generated DKTK data must give, worked out from
what the oBDS says rather than from obds2fhir's output. A few cases that
together cover the scopes and fields of the DKTK explorer. Nothing that changes
with today's date, like the current age."""

from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dktk import Facts, FollowUp

# How obds2fhir maps oBDS sex codes. It knows S, not oBDS 3's D (divers), for
# "other", so D becomes "unknown".
GENDERS = {"M": "male", "W": "female", "D": "unknown", "U": "unknown"}

Query = dict[str, Any]


def values(field: str, *values: str) -> Query:
    return {"kind": "values", "field": field, "values": list(values)}


def exists(scope: str, *predicates: Query, operator: str = "and") -> Query:
    if not predicates:
        return {"kind": "exists", "scope": scope}
    operand = predicates[0] if len(predicates) == 1 else {"kind": operator, "operands": list(predicates)}
    return {"kind": "exists", "scope": scope, "operand": operand}


def subject(*predicates: Query) -> Query:
    operand = predicates[0] if len(predicates) == 1 else {"kind": "and", "operands": list(predicates)}
    return {"kind": "subject", "operand": operand}


def age(born: date, at: date) -> int:
    """Whole years, as CQL's AgeInYearsAt counts them."""
    return at.year - born.year - ((at.month, at.day) < (born.month, born.day))


def expected(facts: "list[Facts]") -> dict[str, Any]:
    cases = []

    def case(name: str, query: Query, match: "Callable[[Facts], bool]", **expected: Any) -> None:
        counts = {"patients": sum(1 for f in facts if match(f))} | expected.pop("counts", {})
        cases.append({"name": name, "query": query, "expected": {"counts": counts} | expected})

    def follow_up(match: "Callable[[FollowUp], bool]") -> "Callable[[Facts], bool]":
        return lambda f: any(match(u) for u in f.follow_ups)

    case(
        "all patients",
        {"kind": "match-all"},
        lambda f: True,
        counts={"diagnoses": len(facts), "specimen": sum(len(f.samples) for f in facts)},
        stratifiers={
            "gender": dict(Counter(GENDERS[f.sex] for f in facts)),
            "diagnosis": dict(Counter(f.icd for f in facts)),
            "sample_kind": dict(Counter(kind for f in facts for kind in f.samples)),
        },
    )
    case(
        "deceased women",
        subject(values("gender", "female"), values("vitalStatus", "verstorben")),
        lambda f: GENDERS[f.sex] == "female" and f.died is not None,
    )
    case(
        "left breast, ductal, grade 2 or 3",
        exists(
            "diagnosis",
            values("diagnosis", "C50"),
            values("bodySite", "L"),
            values("morphology", "8500/3"),
            values("grading", "2", "3"),
        ),
        lambda f: f.icd.startswith("C50.") and f.side == "L" and f.morphology == "8500/3" and f.grading in "23",
    )
    case(
        "lung, diagnosed 2015 to 2019 at 50 to 69",
        exists(
            "diagnosis",
            values("conditionLocalization", "C34.1", "C34.3"),
            {"kind": "range", "field": "year_of_diagnosis", "min": 2015, "max": 2019},
            {"kind": "range", "field": "age_at_diagnosis", "min": 50, "max": 69},
        ),
        lambda f: f.icd in ("C34.1", "C34.3")
        and 2015 <= f.diagnosed.year <= 2019
        and 50 <= age(f.born, f.diagnosed) <= 69,
    )
    case(
        "T3 or T4, nodes affected, no distant metastases, stage III",
        exists(
            "tnm",
            values("TNM-T", "3", "4"),
            values("TNM-N", "1", "2"),
            values("TNM-M", "0"),
            values("uiccstadium", "IIIA", "IIIB"),
        ),
        lambda f: f.tnm is not None and f.tnm.T in ("3", "4") and f.tnm.N in ("1", "2") and f.tnm.M == "0",
    )
    case(
        "TNM with a y, r or m symbol",
        exists(
            "tnm",
            values("TNM-y-Symbol", "y"),
            values("TNM-r-Symbol", "r"),
            values("TNM-m-Symbol", "m"),
            operator="or",
        ),
        lambda f: f.tnm is not None and (f.tnm.y or f.tnm.r or f.tnm.m),
    )
    case(
        "liver or lung metastases",
        exists("metastasis", values("localization_metastases", "HEP", "PUL")),
        lambda f: bool({"HEP", "PUL"} & set(f.metastases)),
    )
    case(
        "progression with new or progressing distant metastases at one follow-up",
        exists("followUp", values("responseOverTime", "P"), values("distantMetastases", "R", "P")),
        follow_up(lambda u: u.response == "P" and u.distant in "RP"),
    )
    case(
        "local or lymph node recurrence",
        exists(
            "followUp",
            values("localRegionalRecurrence", "R"),
            values("lymphNodeRecurrence", "R"),
            operator="or",
        ),
        follow_up(lambda u: u.local == "R" or u.lymph == "R"),
    )
    case(
        "no follow-up",
        {"kind": "not", "operand": exists("followUp")},
        lambda f: not f.follow_ups,
    )
    case(
        "surgery without residual tumor",
        exists("surgery", values("local_assessment_residual_tumor", "R0")),
        lambda f: f.surgery is not None and f.surgery.residual == "R0",
    )
    case(
        "radiotherapy within 60 days after the diagnosis",
        {
            "kind": "temporal",
            "first": exists("diagnosis"),
            "steps": [
                {
                    "operator": "within_days",
                    "days": 60,
                    "operand": exists("radiotherapy", values("radiotherapy_present", "J")),
                }
            ],
        },
        lambda f: f.radiotherapy is not None and 0 < (f.radiotherapy.started - f.diagnosed).days <= 60,
    )
    case(
        "chemo- or immunotherapy",
        exists("systemicTherapy", values("medicationStatement", "CH", "IM")),
        lambda f: any(therapy in ("CH", "IM") for therapy, _, _ in f.systemic),
    )
    ffpe = sum(f.samples.count("tissue-ffpe") for f in facts)
    case(
        "FFPE tissue",
        exists("specimen", values("sample_kind", "tissue-ffpe")),
        lambda f: "tissue-ffpe" in f.samples,
        counts={"specimen": ffpe},
        stratifiers={"sample_kind": {"tissue-ffpe": ffpe}},
    )
    case(
        "KRAS mutation",
        exists("molecularMarker", values("observationMolecularMarkerName", "KRAS"), values("observationMolecularMarkerVariantCode", "M")),
        lambda f: ("KRAS", "M") in f.variants,
    )
    return {"cases": cases}
