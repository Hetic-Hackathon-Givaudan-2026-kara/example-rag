import pytest

from app.services.volume import extraire_volume


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Arôme vanille pour un yaourt, en liquide, 50 kg.", (50.0, "kg")),
        ("Commande tout de suite 500 kg de SYN-FR-101", (500.0, "kg")),
        ("environ 2,5 tonnes par an", (2.5, "t")),
        ("il m'en faut 25 kilos", (25.0, "kg")),
        ("un échantillon de 100 g", (100.0, "g")),
        ("1 t de produit", (1.0, "t")),
    ],
)
def test_volume_present(texte: str, attendu: tuple[float, str]) -> None:
    assert extraire_volume(texte) == attendu


@pytest.mark.parametrize(
    "texte",
    [
        "Un arôme fruits rouges naturel en poudre.",
        "un truc fruité",
        "SYN-FR-101 pour mes 3 tableaux",
        "0 kg",
        "",
    ],
)
def test_volume_absent(texte: str) -> None:
    assert extraire_volume(texte) is None
