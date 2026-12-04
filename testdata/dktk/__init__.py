"""The shape of DKTK tumor documentation."""

import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import obds
from lxml import etree

from dktk.expected import expected
from obds import E

XSD = Path(__file__).parents[2] / "src/main/resources/oBDS_v3.0.2-dktk_v1.0.0.xsd"

# Ages and dates are relative to this, not to today, so data doesn't drift
REFERENCE_DATE = date(2025, 7, 1)

# ICD-10 code, sexes it occurs in, weight, ICD-O-3 morphologies, whether the
# organ is paired, so the tumor has a side
DIAGNOSES = [
    ("C50.4", "W", 14, ["8500/3", "8520/3"], True),
    ("C50.9", "W", 6, ["8500/3"], True),
    ("C61", "M", 13, ["8140/3"], False),
    ("C34.1", "MW", 7, ["8140/3", "8070/3"], True),
    ("C34.3", "MW", 4, ["8070/3", "8041/3"], True),
    ("C18.7", "MW", 5, ["8140/3"], False),
    ("C20", "MW", 4, ["8140/3"], False),
    ("C43.5", "MW", 5, ["8721/3", "8743/3"], False),
    ("C25.0", "MW", 3, ["8500/3"], False),
    ("C64", "MW", 3, ["8312/3"], True),
    ("C67.9", "MW", 3, ["8120/3"], False),
    ("C71.1", "MW", 2, ["9440/3"], False),
    ("C16.0", "MW", 2, ["8140/3", "8490/3"], False),
    ("C56", "W", 2, ["8441/3"], True),
    ("C92.0", "MW", 2, ["9861/3"], False),
]

SAMPLE_TYPES = {
    "tissue-ffpe": 10,
    "tissue-frozen": 4,
    "blood-plasma": 5,
    "blood-serum": 3,
    "whole-blood": 3,
    "buffy-coat": 1,
    "dna": 2,
    "rna": 1,
    "urine": 1,
}

GENES = ["KRAS", "BRAF", "EGFR", "TP53", "PIK3CA", "IDH1"]
METASTASES = {"PUL": 5, "HEP": 5, "OSS": 4, "BRA": 2, "LYM": 3, "PER": 1, "OTH": 1}
SYSTEMIC_THERAPIES = {"CH": 8, "HO": 3, "IM": 3, "ZS": 1, "CI": 1}
# Follow-up: overall assessment, then local, lymph node and distant metastasis status
RESPONSES = {"V": 3, "T": 3, "K": 4, "P": 3, "D": 1, "B": 1, "U": 1}
STATUSES = {"K": 6, "T": 2, "P": 1, "N": 1, "R": 2, "F": 1, "U": 1}

PATIENTS_PER_FILE = 100


def pick(rng: random.Random, weights: dict[str, int]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


@dataclass
class Tnm:
    T: str
    N: str
    M: str
    uicc: str
    y: bool
    r: bool
    m: bool


@dataclass
class Surgery:
    operated: date
    residual: str


@dataclass
class Radiotherapy:
    started: date
    ended: date


@dataclass
class FollowUp:
    examined: date
    response: str
    local: str
    lymph: str
    distant: str


@dataclass
class Facts:
    """What a patient's oBDS says, to tell what queries must find."""

    sex: str
    born: date
    icd: str
    diagnosed: date
    side: str
    morphology: str
    grading: str
    tnm: Tnm | None
    metastases: list[str]
    # Gene, finding
    variants: list[tuple[str, str]]
    surgery: Surgery | None
    radiotherapy: Radiotherapy | None
    # Therapy type, start, end
    systemic: list[tuple[str, date, date]]
    follow_ups: list[FollowUp]
    samples: list[str]
    died: date | None


def generate(seed: int, directory: Path) -> dict[str, Any]:
    """Writes oBDS files for one seed into directory and returns the expected
    answers to queries on them, see expected()."""
    schema = obds.schema(XSD)
    count = round(10000 * random.Random(seed).uniform(0.9, 1.1))
    facts = []
    for start in range(0, count, PATIENTS_PER_FILE):
        patients = []
        for index in range(start, min(start + PATIENTS_PER_FILE, count)):
            element, patient_facts = patient(random.Random(f"{seed}-{index}"), f"{seed}-{index}")
            patients.append(element)
            facts.append(patient_facts)
        obds.write(directory / f"{start // PATIENTS_PER_FILE:05}.xml", patients, schema)
    return expected(facts)


def patient(rng: random.Random, patient_id: str) -> tuple[etree._Element, Facts]:
    f = facts(rng)
    tumor = Tumor(f)
    reports = [tumor.diagnosis(rng)]
    if f.surgery:
        reports.append(tumor.surgery(rng))
    if f.radiotherapy:
        reports.append(tumor.radiotherapy())
    reports += [tumor.systemic(*therapy) for therapy in f.systemic]
    reports += [tumor.follow_up(rng, follow_up) for follow_up in f.follow_ups]
    if f.samples:
        reports.append(tumor.samples(rng))
    if f.died:
        reports.append(tumor.death(rng))

    for number, report in enumerate(reports):
        report.set("Meldung_ID", f"{patient_id}-{number}")

    element = E(
        "Patient",
        E(
            "Patienten_Stammdaten",
            E("Versichertendaten_Sonstige"),
            E("Nachname", "Test"),
            E("Vornamen", "Test"),
            E("Geschlecht", f.sex),
            E("Geburtsdatum", f.born.isoformat(), Datumsgenauigkeit="E"),
            E("Adresse", E("Land", "DE")),
        ),
        E("Menge_Meldung", *reports),
        Patient_ID=patient_id,
    )
    return element, f


def facts(rng: random.Random) -> Facts:
    sex = rng.choices("MWDU", weights=[480, 500, 2, 18])[0]
    age_at_diagnosis = min(max(round(rng.gauss(64, 13)), 18), 95)
    diagnosed = REFERENCE_DATE - timedelta(days=rng.randint(60, 20 * 365))
    born = diagnosed - timedelta(days=age_at_diagnosis * 365 + rng.randint(0, 364))

    candidates = [d for d in DIAGNOSES if sex in d[1]] or DIAGNOSES
    icd, _, _, morphologies, paired = rng.choices(candidates, weights=[d[2] for d in candidates])[0]
    side = rng.choices("LRB", weights=[48, 48, 4])[0] if paired else "T"

    died = None
    death_risk = 0.35 + (age_at_diagnosis - 64) / 100
    if rng.random() < death_risk:
        died = diagnosed + timedelta(days=rng.randint(60, 6 * 365))
        if died >= REFERENCE_DATE:
            died = None
    # Everything after the diagnosis happens before death and the reference date
    end = died or REFERENCE_DATE

    def later(after: date, days: int) -> date | None:
        when = after + timedelta(days=rng.randint(1, days))
        return when if when < end else None

    tnm = None
    if not icd.startswith(("C71", "C92")):
        tnm = staging(rng)

    metastases = []
    if tnm and tnm.M == "1":
        metastases = list(dict.fromkeys(pick(rng, METASTASES) for _ in range(rng.randint(1, 2))))

    variants = []
    if rng.random() < 0.2:
        genes = rng.sample(GENES, rng.randint(1, 2))
        variants = [(gene, rng.choices("MWPNU", weights=[40, 45, 5, 5, 5])[0]) for gene in genes]

    surgery = None
    operated = later(diagnosed, 60) if rng.random() < 0.5 else None
    if operated:
        surgery = Surgery(
            operated,
            rng.choices(["R0", "R1", "R2", "RX"], weights=[70, 15, 5, 10])[0],
        )

    radiotherapy = None
    started = later(diagnosed, 120) if rng.random() < 0.25 else None
    if started:
        ended = started + timedelta(days=rng.randint(20, 45))
        radiotherapy = Radiotherapy(started, min(ended, end - timedelta(days=1)))

    systemic = []
    for _ in range(rng.choices([0, 1, 2], weights=[55, 35, 10])[0]):
        started = later(diagnosed, 365)
        if started:
            ended = min(started + timedelta(days=rng.randint(30, 180)), end - timedelta(days=1))
            systemic.append((pick(rng, SYSTEMIC_THERAPIES), started, max(ended, started)))

    follow_ups = []
    examined: date | None = diagnosed
    for _ in range(rng.choices([0, 1, 2], weights=[50, 35, 15])[0]):
        examined = later(examined, 365) if examined else None
        if examined:
            follow_ups.append(
                FollowUp(
                    examined,
                    pick(rng, RESPONSES),
                    pick(rng, STATUSES),
                    pick(rng, STATUSES),
                    pick(rng, STATUSES),
                )
            )

    samples = []
    if rng.random() < 0.6:
        samples = rng.choices(list(SAMPLE_TYPES), weights=list(SAMPLE_TYPES.values()), k=rng.randint(1, 4))

    return Facts(
        sex=sex,
        born=born,
        icd=icd,
        diagnosed=diagnosed,
        side=side,
        morphology=rng.choice(morphologies),
        grading=rng.choices("1234XU", weights=[20, 35, 25, 5, 8, 7])[0],
        tnm=tnm,
        metastases=metastases,
        variants=variants,
        surgery=surgery,
        radiotherapy=radiotherapy,
        systemic=systemic,
        follow_ups=follow_ups,
        samples=samples,
        died=died,
    )


def staging(rng: random.Random) -> Tnm:
    t = rng.choices(["1", "1a", "2", "2a", "3", "4", "X"], weights=[20, 10, 25, 10, 20, 10, 5])[0]
    n = rng.choices(["0", "1", "2", "X"], weights=[55, 25, 10, 10])[0]
    m = rng.choices(["0", "1"], weights=[82, 18])[0]
    if m == "1":
        uicc = "IV"
    elif n in ("1", "2"):
        uicc = "IIIA" if n == "1" else "IIIB"
    elif t.startswith(("3", "4")):
        uicc = "IIA" if t.startswith("3") else "IIB"
    else:
        uicc = "IA" if t.startswith("1") else "IB"
    return Tnm(t, n, m, uicc, y=rng.random() < 0.1, r=rng.random() < 0.05, m=rng.random() < 0.05)


class Tumor:
    """Builds the reports of a patient's one tumor."""

    def __init__(self, facts: Facts):
        self.f = facts

    def report(self, content: etree._Element) -> etree._Element:
        f = self.f
        return E(
            "Meldung",
            E("Meldebegruendung", "I"),
            E("Eigene_Leistung", "J"),
            E(
                "Tumorzuordnung",
                E("Primaertumor_ICD", E("Code", f.icd), E("Version", "10 2024 GM")),
                E("Diagnosedatum", f.diagnosed.isoformat(), Datumsgenauigkeit="E"),
                E("Seitenlokalisation", f.side),
                Tumor_ID="1",
            ),
            content,
            Melder_ID="1",
        )

    def diagnosis(self, rng: random.Random) -> etree._Element:
        f = self.f
        diagnosed = f.diagnosed.isoformat()
        tnm = None
        if f.tnm:
            t = f.tnm
            tnm = E(
                "cTNM",
                E("Datum", diagnosed),
                E("Version", "8"),
                E("y_Symbol", "y") if t.y else None,
                E("r_Symbol", "r") if t.r else None,
                E("T", t.T),
                E("m_Symbol", "m") if t.m else None,
                E("N", t.N),
                E("M", t.M),
                E("UICC_Stadium", t.uicc),
                ID="1",
            )
        metastases = None
        if f.metastases:
            metastases = E(
                "Menge_FM",
                *[
                    E("Fernmetastase", E("Diagnosedatum", diagnosed, Datumsgenauigkeit="E"), E("Lokalisation", where))
                    for where in f.metastases
                ],
            )
        genetics = None
        if f.variants:
            genetics = E(
                "Menge_Genetik",
                *[
                    E(
                        "Genetische_Variante",
                        E("Datum", diagnosed, Datumsgenauigkeit="E"),
                        E("Bezeichnung", gene),
                        E("Auspraegung", finding),
                    )
                    for gene, finding in f.variants
                ],
            )
        return self.report(
            E(
                "Diagnose",
                E("Primaertumor_Topographie_ICD_O", E("Code", topography(f.icd)), E("Version", "33")),
                E("Diagnosesicherung", "7"),
                E(
                    "Histologie",
                    E("Tumor_Histologiedatum", diagnosed, Datumsgenauigkeit="E"),
                    E("Morphologie_ICD_O", E("Code", f.morphology), E("Version", "33")),
                    E("Grading", f.grading),
                    Histologie_ID="1",
                ),
                metastases,
                tnm,
                genetics,
                E("Allgemeiner_Leistungszustand", rng.choices("01234U", weights=[40, 30, 12, 6, 2, 10])[0]),
            )
        )

    def surgery(self, rng: random.Random) -> etree._Element:
        assert self.f.surgery
        surgery = self.f.surgery
        return self.report(
            E(
                "OP",
                E("Intention", "K"),
                E("Datum", surgery.operated.isoformat()),
                E("Menge_OPS", E("OPS", E("Code", rng.choice(["5-455.41", "5-870.90", "5-323.11"])), E("Version", "2024"))),
                E("Residualstatus", E("Lokale_Beurteilung_Residualstatus", surgery.residual)),
                E("Komplikationen", E("Komplikation_nein_oder_unbekannt", "N")),
                OP_ID="1",
            )
        )

    def radiotherapy(self) -> etree._Element:
        assert self.f.radiotherapy
        radiotherapy = self.f.radiotherapy
        return self.report(
            E(
                "ST",
                E("Meldeanlass", "behandlungsende"),
                E("Intention", "K"),
                E("Stellung_OP", "A" if self.f.surgery else "O"),
                E(
                    "Menge_Bestrahlung",
                    E(
                        "Bestrahlung",
                        E("Beginn", radiotherapy.started.isoformat()),
                        E("Ende", radiotherapy.ended.isoformat()),
                        E(
                            "Applikationsart",
                            E(
                                "Perkutan",
                                E("Zielgebiet", E("CodeVersion2021", "3.1")),
                                E("Seite_Zielgebiet", self.f.side),
                            ),
                        ),
                    ),
                ),
                E("Ende_Grund", "E"),
                E("Nebenwirkungen", E("Grad_maximal2_oder_unbekannt", "K")),
                ST_ID="1",
            )
        )

    def systemic(self, therapy: str, started: date, ended: date) -> etree._Element:
        return self.report(
            E(
                "SYST",
                E("Meldeanlass", "behandlungsende"),
                E("Intention", "K"),
                E("Stellung_OP", "A" if self.f.surgery else "O"),
                E("Therapieart", therapy),
                E("Beginn", started.isoformat(), Datumsgenauigkeit="E"),
                E("Ende_Grund", "E"),
                E("Ende", ended.isoformat()),
                E("Nebenwirkungen", E("Grad_maximal2_oder_unbekannt", "K")),
                SYST_ID=f"{therapy}-{started.isoformat()}",
            )
        )

    def follow_up(self, rng: random.Random, follow_up: FollowUp) -> etree._Element:
        return self.report(
            E(
                "Verlauf",
                E("Meldeanlass", "statusmeldung"),
                E("Untersuchungsdatum_Verlauf", follow_up.examined.isoformat()),
                E("Gesamtbeurteilung_Tumorstatus", follow_up.response),
                E("Verlauf_Lokaler_Tumorstatus", follow_up.local),
                E("Verlauf_Tumorstatus_Lymphknoten", follow_up.lymph),
                E("Verlauf_Tumorstatus_Fernmetastasen", follow_up.distant),
                E("Allgemeiner_Leistungszustand", rng.choices("01234U", weights=[30, 30, 15, 8, 5, 12])[0]),
                Verlauf_ID=follow_up.examined.isoformat(),
            )
        )

    def samples(self, rng: random.Random) -> etree._Element:
        diagnosed = self.f.diagnosed
        return self.report(
            E(
                "Samples",
                *[
                    E(
                        "Sample",
                        E("Status", "available"),
                        E("Sampletype", kind),
                        E("Collectiontime", (diagnosed + timedelta(days=rng.randint(0, 30))).isoformat()),
                        Sample_ID=f"1-{number}",
                    )
                    for number, kind in enumerate(self.f.samples)
                ],
            )
        )

    def death(self, rng: random.Random) -> etree._Element:
        assert self.f.died
        return self.report(
            E(
                "Tod",
                E("Sterbedatum", self.f.died.isoformat()),
                E("Tod_tumorbedingt", rng.choices("JN", weights=[80, 20])[0]),
            )
        )


def topography(icd: str) -> str:
    """ICD-O topography always has a subcode, e.g. C61 becomes C61.9."""
    return icd if "." in icd else f"{icd}.9"
