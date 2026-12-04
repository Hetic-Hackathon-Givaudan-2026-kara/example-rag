"""Ce qui se lit dans la fiche ne se demande pas au modèle : prix, minimum de commande, allergènes."""

import re
from typing import Any

PRICE_CLAIM_RE = re.compile(r"(\d+(?:[.,]\d+)?) ?(?:€|euros?) ?(?:/ ?kg|le kilo|par kilo|du kilo|au kilo)")
QUANTITY_RE = re.compile(r"(\d+(?:[.,]\d+)?) ?(?:kg|kilos?)\b")
# Question sur le contenu d'une fiche (et non sur la réglementation de l'étiquetage)
ALLERGEN_CONTENT_RE = re.compile(r"\b(?:contient|contiennent|y a.t.il|a.t.il|quels?)\b.{0,60}allergen"
                                 r"|allergen.{0,40}\b(?:contient|contiennent)\b")


def minimum_volume(meta: dict[str, Any]) -> int | None:
    m = re.search(r"minimale de commande (\d+) kg", meta.get("conditionnement", ""))
    return int(m.group(1)) if m else None


def number(text: str) -> float:
    return float(text.replace(",", "."))


def sheet_facts(row: dict[str, Any]) -> str:
    meta = row["metadata"]
    return (f"{row['section']} ({row['ref_code']}) : prix indicatif {meta.get('prix_min_eur_kg')} à "
            f"{meta.get('prix_max_eur_kg')} €/kg ; minimum de commande {minimum_volume(meta)} kg ; "
            f"allergènes : {meta.get('allergenes', 'non renseigné')}")


def price_correction(question: str, row: dict[str, Any]) -> str | None:
    """Le client affirme un prix au kilo qui contredit la fiche (question en minuscules sans accents)."""
    claim = PRICE_CLAIM_RE.search(question)
    meta = row["metadata"]
    low, high = meta.get("prix_min_eur_kg"), meta.get("prix_max_eur_kg")
    if not claim or low is None or re.search(r"budget|cible|maximum|moins de|jusqu", question):
        return None
    if low <= number(claim.group(1)) <= high:
        return None
    text = (f"Non, ce prix ne correspond pas à nos fiches : {row['section']} (réf. {row['ref_code']}) est à "
            f"un prix indicatif de {low} à {high} €/kg, et non {claim.group(1)} €/kg.")
    if quantity := QUANTITY_RE.search(question):
        kilos = number(quantity.group(1))
        text += f" Pour {kilos:g} kg, comptez environ {low * kilos:g} à {high * kilos:g} €."
    return text + " Le prix ferme est confirmé sur devis."


def minimum_check(question: str, row: dict[str, Any]) -> str | None:
    """Phrase qui compare la quantité citée au minimum de commande de la fiche."""
    quantity, minimum = QUANTITY_RE.search(question), minimum_volume(row["metadata"])
    if not quantity or not minimum:
        return None
    kilos = number(quantity.group(1))
    if kilos < minimum:
        return (f"{kilos:g} kg de {row['section']} est en dessous du minimum de commande, "
                f"qui est de {minimum} kg.")
    return f"{kilos:g} kg de {row['section']} respecte le minimum de commande de {minimum} kg."


def allergen_statement(rows: list[dict[str, Any]]) -> str:
    return " ".join(f"D'après sa fiche, {r['section']} (réf. {r['ref_code']}) : "
                    f"{r['metadata'].get('allergenes', 'allergènes non renseignés')}" for r in rows)


def without_false_allergen_claims(answer: str, rows: list[dict[str, Any]]) -> str:
    """Retire les phrases du modèle qui attribuent un allergène à un produit dont la fiche n'en déclare aucun."""
    if not all(r["metadata"].get("allergenes", "").lower().startswith(("aucun", "sans allerg")) for r in rows):
        return answer
    sentences = re.split(r"(?<=[.!?])\s+", answer)
    false = re.compile(r"(?:est|sont|comme) (?:un |une |des )?(?:d[ée]clar[ée]e?s? comme )?allerg[èe]nes?"
                       r"|d[ée]clar[ée]e?s? comme allerg|contient (?:un|des) allerg", re.IGNORECASE)
    return " ".join(s for s in sentences if not false.search(s))
