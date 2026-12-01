"""Allergy and interaction safety check for a case sheet's medications.

Same honesty pattern as drug_interactions.py: a small CURATED table of
common drug classes, matched on lowercase generic names. It only catches
what is listed. A medicine or allergy outside the table is not declared
safe — the screen tells the doctor how many allergies were checked, and the
doctor stays responsible for the decision.
"""

import re

from pydantic import BaseModel

from models.report import InteractionWarning
from services.drug_interactions import check_interactions


class AllergyWarning(BaseModel):
    allergy: str
    medication: str
    message: str


class SafetyCheck(BaseModel):
    allergies_recorded: list[str]
    allergy_warnings: list[AllergyWarning]
    interaction_warnings: list[InteractionWarning]


_CLASSES: dict[str, set[str]] = {
    "penicillin": {
        "penicillin", "amoxicillin", "ampicillin", "cloxacillin", "dicloxacillin",
        "piperacillin", "benzylpenicillin", "amoxiclav", "co-amoxiclav", "augmentin",
        "amoxicillin-clavulanate",
    },
    "cephalosporin": {
        "cephalexin", "cefixime", "cefuroxime", "ceftriaxone", "cefpodoxime",
        "cefadroxil", "cefazolin", "cefotaxime",
    },
    "sulfa": {
        "sulfamethoxazole", "cotrimoxazole", "co-trimoxazole", "sulfasalazine",
        "sulfadiazine", "bactrim", "trimethoprim-sulfamethoxazole",
    },
    "nsaid": {
        "ibuprofen", "diclofenac", "naproxen", "aspirin", "ketorolac", "indomethacin",
        "piroxicam", "aceclofenac", "nimesulide", "mefenamic acid", "etoricoxib",
    },
    "macrolide": {"azithromycin", "clarithromycin", "erythromycin"},
    "fluoroquinolone": {"ciprofloxacin", "levofloxacin", "ofloxacin", "norfloxacin", "moxifloxacin"},
}

_ALIASES = {
    "penicillins": "penicillin",
    "sulpha": "sulfa",
    "sulphonamide": "sulfa",
    "sulfonamide": "sulfa",
    "sulfa drugs": "sulfa",
    "nsaids": "nsaid",
    "cephalosporins": "cephalosporin",
    "macrolides": "macrolide",
    "quinolone": "fluoroquinolone",
    "quinolones": "fluoroquinolone",
}


def _has(term: str, text: str) -> bool:
    """Whole-word match, so an allergy to "pan" never hits "pantoprazole"."""
    return re.search(rf"(?<![a-z]){re.escape(term)}(?![a-z])", text) is not None


# Allergy classes that are known to sometimes cross-react.
_CROSS: dict[str, tuple[str, ...]] = {"penicillin": ("cephalosporin",)}


def _norm(s: str) -> str:
    s = s.strip().lower()
    return _ALIASES.get(s, s)


def check_allergies(allergies: list[str], medication_names: list[str]) -> list[AllergyWarning]:
    out: list[AllergyWarning] = []
    seen: set[tuple[str, str]] = set()
    for raw_allergy in allergies:
        allergy = _norm(raw_allergy)
        if not allergy:
            continue
        # Classes this allergy belongs to: itself (if it names a class) or
        # any class that lists it as a member drug.
        classes = {c for c, members in _CLASSES.items() if allergy == c or allergy in members}
        for med in medication_names:
            m = med.strip().lower()
            if not m:
                continue
            message = None
            if _has(allergy, m):
                message = f"Patient has a recorded allergy to {raw_allergy.strip()}."
            else:
                for c in classes:
                    if any(_has(member, m) for member in _CLASSES[c]):
                        message = (
                            f"Patient has a recorded allergy to {raw_allergy.strip()}; "
                            f"{med.strip()} is in the same drug class ({c})."
                        )
                        break
            if not message:
                for c in classes:
                    for other in _CROSS.get(c, ()):
                        if any(_has(member, m) for member in _CLASSES[other]):
                            message = (
                                f"Patient has a recorded allergy to {raw_allergy.strip()}; "
                                f"{med.strip()} ({other}) can cross-react - check before prescribing."
                            )
            if message and (raw_allergy.lower(), m) not in seen:
                seen.add((raw_allergy.lower(), m))
                out.append(AllergyWarning(allergy=raw_allergy.strip(), medication=med.strip(), message=message))
    return out


def run_safety_check(allergies: list[str], medication_names: list[str]) -> SafetyCheck:
    return SafetyCheck(
        allergies_recorded=allergies,
        allergy_warnings=check_allergies(allergies, medication_names),
        interaction_warnings=check_interactions(medication_names),
    )
