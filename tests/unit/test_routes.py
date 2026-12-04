"""Les six routes, avec un faux modèle et un faux dépôt."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeLLM, FakeRepository

PROTECTED = [
    ("/search", {"question": "vanille"}),
    ("/answer", {"question": "vanille"}),
    ("/brief", {"message": "vanille"}),
    ("/match", {"brief": {}}),
    ("/criteria", {"text": "vanille", "families": [], "applications": []}),
    ("/similarity", {"text": "vanille", "codes": []}),
    ("/nota/understand", {"text": "vanille", "vocab": {}}),
    ("/nota/suggest", {"text": "vanille", "slot": "notes", "options": [{"id": "vanille", "label": "Vanille"}]}),
    ("/nota/synthesis", {"verbatim": "vanille"}),
]


def test_health_needs_no_key(client: TestClient) -> None:
    response = client.get("/health", headers={"x-api-key": ""})
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize(("path", "body"), PROTECTED)
def test_protected_routes_reject_a_wrong_key(client: TestClient, path: str, body: dict[str, object]) -> None:
    assert client.post(path, json=body, headers={"x-api-key": "mauvaise"}).status_code == 401


def test_search_returns_passages(client: TestClient) -> None:
    passages = client.post("/search", json={"question": "vanille", "top_k": 2}).json()
    assert len(passages) == 2
    assert {"id", "section", "source", "score", "doc_type", "ref_code", "content"} <= passages[0].keys()


def test_answer_off_topic_skips_the_model(client: TestClient, repo: FakeRepository) -> None:
    repo.score = 0.2
    body = client.post("/answer", json={"question": "Quelle est la capitale du Pérou ?"}).json()
    assert body["model"] == "garde-fou"
    assert body["sources"] == []


def test_answer_discards_unsourced_numbers(client: TestClient, llm: FakeLLM) -> None:
    llm.text = "Comptez 987654 euros."
    body = client.post("/answer", json={"question": "Quel arôme pour une boisson ?"}).json()
    assert "987654" not in body["answer"]


def test_brief_reads_volume_and_constraints_with_rules(client: TestClient, llm: FakeLLM) -> None:
    llm.json = {"application": "boisson", "profil_olfactif": "vanille"}
    message = "Arôme vanille naturel pour une boisson, 800 kg"
    body = client.post("/brief", json={"message": message}).json()
    assert body["volume"] == "800 kg"
    assert body["contraintes"] == "naturel"
    assert body["profil_olfactif"] == "vanille"


def test_match_without_context_asks_for_the_application(client: TestClient) -> None:
    body = client.post("/match", json={"brief": {}}).json()
    assert body["recommendations"] == []
    assert "application" in body["assistantMessage"]


def test_match_returns_at_most_three_references(client: TestClient) -> None:
    brief = {"application": "boisson", "profil_olfactif": "citron", "volume": "500 kg"}
    body = client.post("/match", json={"brief": brief}).json()
    assert 1 <= len(body["recommendations"]) <= 3
    assert body["recommendations"][0]["quantityKg"] == 500


def test_criteria_ignores_an_unknown_application(client: TestClient, llm: FakeLLM) -> None:
    llm.json = {"family": None, "application": "inconnue"}
    body = client.post("/criteria", json={"text": "x", "families": ["vanille"], "applications": ["soda"]}).json()
    assert body["application"] is None


def test_similarity_scores_each_code(client: TestClient, repo: FakeRepository) -> None:
    code = repo.fiches[0]["ref_code"]
    assert client.post("/similarity", json={"text": "x", "codes": [code]}).json() == {code: 0.8}
    assert client.post("/similarity", json={"text": "x", "codes": []}).json() == {}
