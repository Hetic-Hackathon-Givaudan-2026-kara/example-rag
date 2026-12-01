# Service IA : plateforme de commande intelligente

Service Python / FastAPI du projet « plateforme de commande intelligente » (Givaudan AI Challenge 2026, thématique 02,
équipe Wintchers, groupe 9) : recherche sémantique (RAG PostgreSQL/pgvector) et modèle de langage local (Ollama).
Corpus simulé et sourcé (`data/SOURCES.md`), aucune donnée réelle de Givaudan.

Le code a été développé dans le dossier `ia/` du dépôt de l'application (`hackathon-app`), puis reporté ici.

## Routes

| Route | Clé | Rôle |
| :-- | :-- | :-- |
| `GET /health` | non | État de la base de connaissances et modèles utilisés |
| `POST /search` | oui | Passages retrouvés, sans modèle de langage |
| `POST /answer` | oui | Réponse à une question à partir des passages retrouvés |
| `POST /brief` | oui | Mise à jour du brief à partir d'un message du client |
| `POST /match` | oui | Jusqu'à trois références qui correspondent au brief |
| `POST /criteria` | oui | Famille de goût et application lues dans une demande libre |
| `POST /similarity` | oui | Proximité entre une demande et des fiches |

## Tester dans le Swagger

Prérequis : Python 3.12, Docker (pour la base), [Ollama](https://ollama.com).

    python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
    pip install -r requirements-dev.txt
    cp .env.example .env                                # puis choisir sa valeur d'API_KEY
    docker compose up -d                                # PostgreSQL 17 + pgvector
    ollama pull qwen2.5:3b
    ollama pull nomic-embed-text
    python -m scripts.ingest                            # indexe le corpus de data/
    uvicorn app.main:app --port 8000

Ouvrir `http://localhost:8000/docs`, cliquer sur **Authorize**, saisir la valeur d'`API_KEY`, puis « Try it out ».

Sans Docker : un PostgreSQL avec l'extension `vector` suffit, à indiquer dans `DATABASE_URL`.

Exemples de corps de requête :

| Route | Corps |
| :-- | :-- |
| `/search`, `/answer` | `{"question": "Quel arôme pêche résiste à un traitement UHT ?"}` |
| `/brief` | `{"message": "Je cherche un arôme vanille naturel pour une boisson protéinée, 800 kg"}` |
| `/match` | `{"brief": {"application": "boisson protéinée en poudre", "profil_olfactif": "vanille", "volume": "800 kg"}}` |
| `/criteria` | `{"text": "Un arôme vanille pour un yaourt", "families": ["vanille"], "applications": ["produit laitier"]}` |
| `/similarity` | `{"text": "vanille", "codes": ["aroma-citrus-001"]}` |

Erreurs : `401` clé absente ou fausse, `422` corps invalide, `502` Ollama injoignable, `503` base injoignable ou vide.
Le premier appel au modèle est lent (chargement en mémoire).

## Structure

    app/api/           routes HTTP, clé d'API et assemblage des dépendances
    app/services/      logique métier : brief, recommandations, réponses, critères, indexation
    app/clients/       Ollama
    app/repositories/  accès à PostgreSQL/pgvector
    app/schemas/       forme des données
    app/core/          configuration, erreurs
    data/              corpus et jeu d'évaluation
    scripts/           indexation, évaluation, export du contrat
    docs/              architecture, conventions, une note par branche

## Qualité

    ruff check .
    mypy
    pytest
    python -m scripts.evaluate            # recherche ; ajouter --answers pour les réponses

La CI (GitHub Actions) lance `ruff`, `mypy` et `pytest` à chaque push. Les tests n'ont besoin ni d'Ollama ni de la base.
Contrat d'API : `openapi.yaml`.

## Origine et licence

Le projet est parti de l'exemple de RAG de `hmicn/example-rag`, conservé sous le tag `example-rag-original`.
Licence : non définie à ce jour, à décider par l'équipe.
