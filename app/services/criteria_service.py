"""Lecture des critères (famille, application) d'une demande libre."""

import json

from app.clients.protocols import LLMClient
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.journey import CriteriaRequest, CriteriaResponse
from app.services.families import family_for
from app.services.retrieval import run_search

CRITERIA_PROMPT = """Tu extrais deux critères de la demande d'arôme alimentaire d'un acheteur B2B.
- family : la famille de goût demandée, parmi la liste des familles. Un mot vague comme « gourmand »,
  « fruité » ou « original » ne désigne pas une famille : mets null.
- application : le produit fini du client, parmi la liste des applications ; null si aucune ne correspond.
N'invente rien : une information absente de la demande vaut null. Réponds uniquement avec l'objet JSON."""


CRITERIA_EXAMPLES = [
    ("Un goût gourmand pour un yaourt", {"family": None, "application": "produit laitier"}),
    ("Une note de fruits des bois pour un smoothie", {"family": "fruits rouges", "application": "jus et smoothie"}),
    ("Quelque chose d'exotique pour une boisson énergisante",
     {"family": "fruits tropicaux", "application": "boisson énergisante"}),
    ("Un arôme pour notre nouvelle gamme", {"family": None, "application": None}),
]


def read_criteria(body: CriteriaRequest, repo: KnowledgeRepository, llm: LLMClient) -> CriteriaResponse:
    schema = {
        "type": "object",
        "properties": {
            "family": {"enum": [*body.families, None]},
            "application": {"enum": [*body.applications, None]},
        },
        "required": ["family", "application"],
    }
    messages = [{"role": "system", "content": CRITERIA_PROMPT + f"\nFamilles : {body.families}"
                 f"\nApplications : {body.applications}"}]
    for text, answer in CRITERIA_EXAMPLES:
        messages += [{"role": "user", "content": text},
                     {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}]
    messages.append({"role": "user", "content": body.text})
    raw = llm.chat_json(messages, schema) or {}

    family = raw.get("family") if raw.get("family") in body.families else None
    if family:
        nearest = run_search(repo, llm, body.text, 3, doc_types=["fiche_produit"], category="Flavor")
        nearest_families = {family_for(r["metadata"] | {"nom": r["section"]}) for r in nearest}
        if family not in nearest_families:
            family = None  # le modèle et la recherche ne concordent pas : on posera la question
    return CriteriaResponse(
        family=family,
        application=raw.get("application") if raw.get("application") in body.applications else None,
    )
