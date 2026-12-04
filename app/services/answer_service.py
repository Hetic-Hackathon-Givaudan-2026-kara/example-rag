"""Réponses aux questions libres, avec garde-fous (hors sujet, chiffres non sourcés)."""

import re

from app.clients.protocols import LLMClient
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.rag import Answer, Question
from app.services.retrieval import run_search, to_source
from app.services.text import is_grounded, normalize

ANSWER_PROMPT = """Tu es l'assistant technique de SmartOrder, une plateforme B2B de commande d'arômes et de fragrances.
Règles :
- Réponds UNIQUEMENT à partir des extraits fournis. Cite les références produit (ref_code) quand tu en recommandes.
- Si l'information n'est pas dans les extraits, dis-le simplement et propose de contacter l'interlocuteur commercial.
- N'invente jamais de prix, de délai ou de chiffre absent des extraits.
- Si la question n'a aucun rapport avec les arômes, les fragrances ou les commandes, \
réponds que tu ne traites que ces sujets.
- Réponds en français, en 2 à 5 phrases, sur un ton professionnel."""


# En dessous de ce score, aucun passage du corpus ne traite la question (mesuré : hors sujet ≤ 0,65,
# questions métier ≥ 0,71) : on répond sans appeler le LLM
OFF_TOPIC_SCORE = 0.68
OFF_TOPIC_ANSWER = ("Je suis l'assistant SmartOrder : je réponds uniquement aux questions sur les arômes, "
                    "les fragrances, leur réglementation et vos commandes d'échantillons.")
NOT_FOUND_ANSWER = ("Je ne trouve pas cette information précise dans nos documents. "
                    "Votre interlocuteur commercial pourra vous la confirmer.")
# Vocabulaire du métier : une question qui l'emploie n'est jamais hors sujet, même avec un score faible
DOMAIN_RE = re.compile(
    r"\b(?:arome|aromes|fragrance|parfum|saveur|gout|odeur|note|reglement\w*|allergen\w*|etiquet\w*|"
    r"naturel|fema|gras|ifra|dosage|doser|echantillon\w*|command\w*|livraison|incoterm\w*|catalogue|"
    r"boisson\w*|uht|pasteuris\w*|emulsion|poudre|conservation|coumarine|limonene)\b"
)
GENERIC_HEADS = {"fruit", "fleur", "jardin", "feuille", "zeste", "orange"}


def named_products(repo: KnowledgeRepository, question: str) -> list[str]:
    """ref_code des produits du catalogue cités par leur nom dans la question."""
    product_names = [(normalize(name), ref) for name, ref in repo.product_names()]
    question = normalize(question)
    # Le nom complet, ou son premier mot distinctif (« cannelle » pour « Cannelle de Ceylan »)
    found = []
    for name, ref in product_names:
        head = name.split()[0]
        distinctive = len(head) >= 5 and head not in GENERIC_HEADS
        if name in question or (distinctive and re.search(rf"\b{re.escape(head)}\b", question)):
            found.append(ref)
    return found


def answer_question(body: Question, repo: KnowledgeRepository, llm: LLMClient) -> Answer:
    rows = run_search(repo, llm, body.question, body.top_k)
    named = named_products(repo, body.question)
    in_domain = bool(named) or bool(DOMAIN_RE.search(normalize(body.question)))
    if not rows or (rows[0]["score"] < OFF_TOPIC_SCORE and not in_domain):
        return Answer(answer=OFF_TOPIC_ANSWER, model="garde-fou", sources=[])
    if named:
        # La question cite un produit : on ne donne au LLM que sa fiche (pas celles des voisins)
        rows = [r for r in rows if r["doc_type"] != "fiche_produit" or r["ref_code"] in named]
        if not any(r["ref_code"] in named for r in rows):
            rows = run_search(repo, llm, body.question, len(named), doc_types=["fiche_produit"],
                              ref_codes=named) + rows
    context = "\n\n---\n\n".join(f"[{r['section']} — {r['source']}]\n{r['content']}" for r in rows)
    text = llm.chat([
        {"role": "system", "content": ANSWER_PROMPT},
        {"role": "user", "content": f"Extraits :\n\n{context}\n\nQuestion : {body.question}"},
    ])
    if not is_grounded(text, context + body.question):
        text = NOT_FOUND_ANSWER
    return Answer(answer=text, model=llm.model, sources=[to_source(r) for r in rows])
