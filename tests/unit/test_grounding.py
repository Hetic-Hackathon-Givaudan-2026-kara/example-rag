from typing import Any

import pytest

from app.schemas.brief import BriefExtraction
from app.services.grounding import ground_extraction

DEMO = "Un arôme fruits rouges naturel pour ma boisson protéinée"


def ground(text: str, **fields: Any) -> tuple[BriefExtraction, list[str]]:
    return ground_extraction(BriefExtraction(**fields), text)


def test_traceable_values_are_kept() -> None:
    grounded, dropped = ground(
        DEMO, metier="flavors", application="boisson protéinée", profil_olfactif=["fruits rouges"], naturel=True
    )
    assert dropped == []
    assert grounded.application == "boisson protéinée"
    assert grounded.naturel is True


def test_format_without_a_trace_is_dropped() -> None:
    grounded, dropped = ground(DEMO, format="liquide")
    assert grounded.format is None
    assert dropped == ["format"]


@pytest.mark.parametrize(
    ("text", "value"),
    [("je veux de la poudre", "poudre"), ("un produit prêt à boire", "liquide"), ("PRET A BOIRE", "liquide")],
)
def test_format_with_a_trace_is_kept(text: str, value: str) -> None:
    assert ground(text, format=value)[0].format == value


def test_natural_true_needs_the_word() -> None:
    grounded, dropped = ground("une boisson", naturel=True)
    assert grounded.naturel is None
    assert dropped == ["naturel"]


def test_natural_false_needs_an_artificial_word() -> None:
    assert ground("une boisson", naturel=False)[0].naturel is None
    assert ground("un arôme artificiel", naturel=False)[0].naturel is False


def test_constraint_without_a_trace_is_dropped() -> None:
    grounded, dropped = ground(DEMO, contraintes=["sans sucre"])
    assert grounded.contraintes is None
    assert dropped == ["contraintes"]


def test_constraint_with_a_trace_is_kept() -> None:
    assert ground("un arôme sans sucre", contraintes=["sans sucre"])[0].contraintes == ["sans sucre"]


def test_singular_matches_plural() -> None:
    assert ground(DEMO, profil_olfactif=["fruit rouge"])[0].profil_olfactif == ["fruit rouge"]


def test_only_the_invented_item_of_a_list_is_dropped() -> None:
    grounded, dropped = ground(DEMO, profil_olfactif=["fruits rouges", "vanille"])
    assert grounded.profil_olfactif == ["fruits rouges"]
    assert dropped == ["profil_olfactif"]


def test_partly_invented_application_is_dropped() -> None:
    assert ground(DEMO, application="boisson énergétique")[0].application is None


def test_volume_needs_its_number_in_the_text() -> None:
    volume = {"valeur": 25, "unite": "kg"}
    assert ground("environ 25 kg de vanille", volume=volume)[0].volume is not None
    assert ground(DEMO, volume=volume)[0].volume is None


def test_volume_with_a_decimal_comma() -> None:
    assert ground("2,5 t de vanille", volume={"valeur": 2.5, "unite": "t"})[0].volume is not None


def test_empty_values_are_not_reported_as_dropped() -> None:
    grounded, dropped = ground(DEMO, application="", profil_olfactif=[])
    assert dropped == []
    assert grounded.application is None


def test_metier_is_never_dropped() -> None:
    assert ground("bonjour", metier="fragrances")[0].metier == "fragrances"
