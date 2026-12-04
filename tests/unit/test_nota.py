"""Routes Nota : valeurs prises dans le vocabulaire, chacune justifiée par les mots du client."""

from fastapi.testclient import TestClient

from tests.conftest import FakeLLM

VOCAB = {
    "universe": [{"id": "laitier", "label": "Produits laitiers"}],
    "notes": [{"id": "vanille", "label": "Vanille"}, {"id": "fraise", "label": "Fraise"}],
    "natural": [{"id": "exige", "label": "Naturel exigé"}],
}


def test_understand_keeps_only_quoted_values(client: TestClient, llm: FakeLLM) -> None:
    def model(message: str) -> dict[str, object]:
        if message == "Un yaourt à la vanille, naturel":
            return {"universe": "laitier", "notes": ["vanille"], "natural": "exige", "unitsPerYear": None,
                    "custom": None, "evidence": {"notes": "vanille", "natural": "naturel", "universe": "glace"}}
        return {}

    llm.json = model
    body = client.post("/nota/understand", json={"text": "Un yaourt à la vanille, naturel", "vocab": VOCAB}).json()
    assert body["slots"] == {"notes": ["vanille"], "natural": "exige"}
    assert body["evidence"] == {"notes": "vanille", "natural": "naturel"}
    assert body["rejected"] == ["universe"]


def test_suggest_never_invents_an_option(client: TestClient, llm: FakeLLM) -> None:
    llm.json = {"value": "chocolat", "confident": True}
    body = client.post("/nota/suggest", json={"text": "cacao", "slot": "notes",
                                               "options": VOCAB["notes"]}).json()
    assert body == {"value": None, "confident": False, "model": "faux-modele"}


def test_model_failure_gives_503(client: TestClient, llm: FakeLLM) -> None:
    llm.json = None
    response = client.post("/nota/synthesis", json={"verbatim": "Un goût de bacon pour un shake"})
    assert response.status_code == 503
