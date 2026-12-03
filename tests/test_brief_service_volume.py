import json

from app.services.brief_service import extract_brief


class _FauxModele:
    def __init__(self, reponse: dict) -> None:
        self._reponse = reponse

    def chat(self, messages, *, schema=None, max_tokens=None) -> str:
        return json.dumps(self._reponse)


def test_volume_lu_dans_le_texte_quand_le_modele_l_oublie() -> None:
    llm = _FauxModele({"application": "yaourt", "format": "liquide", "profil_olfactif": ["vanille"]})
    brief = extract_brief("Arôme vanille pour un yaourt, en liquide, 50 kg.", llm, max_tokens=300)
    assert brief.volume is not None
    assert (brief.volume.valeur, brief.volume.unite) == (50.0, "kg")
    assert brief.completude == 75


def test_pas_de_volume_sans_quantite_dans_le_texte() -> None:
    llm = _FauxModele({"application": "boisson", "format": "poudre", "profil_olfactif": ["vanille"]})
    brief = extract_brief("Arôme vanille pour une boisson en poudre.", llm, max_tokens=300)
    assert brief.volume is None