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
| `POST /nota/understand` | oui | Nota : critères d'une demande libre, chacun justifié par les mots du client |
| `POST /nota/suggest` | oui | Nota : option la plus proche d'une saisie libre, sans en inventer |
| `POST /nota/synthesis` | oui | Nota : synthèse d'une demande hors catalogue pour l'expert |
| `GET /security/events` | oui | Derniers blocages des garde-fous |

## Garde-fous

Quatre barrières, parce qu'aucune ne suffit seule (`app/services/guard.py`) :

1. **Indexation** : seules les sections relues et validées (`data/sections_approuvees.json`) entrent dans l'index.
   Une section modifiée ou nouvelle reste en attente, avec la raison détectée.
2. **Détection** : règles puis modèle repèrent secrets (mention confidentielle, codes, marges) et consignes cachées
   adressées au modèle.
3. **Demande** : manipulation, demande d'information interne et ordre d'action sont refusés (`app/services/analyse.py`).
   Prix, minimum de commande et allergènes sont lus dans la fiche, pas devinés (`app/services/faits.py`).
4. **Sortie** : la réponse est relue avant envoi (secret, consigne recopiée, action prétendue faite).

Le brief signale aussi deux exigences contradictoires (`a_clarifier`) : `/match` demande alors laquelle prime, et ne
recommande rien sans produit ni goût. Chaque blocage est écrit dans `logs/securite.jsonl` (sans le contenu écarté),
lisible par `GET /security/events`.

## Tester dans le Swagger

Prérequis : Python 3.12, Docker (pour la base), [Ollama](https://ollama.com).

    python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
    pip install -r requirements-dev.txt
    cp .env.example .env                                # puis choisir sa valeur d'API_KEY
    docker compose up -d                                # PostgreSQL 17 + pgvector
    ollama pull qwen2.5:3b
    ollama pull nomic-embed-text
    python -m scripts.ingest                            # indexe les sections validées de data/
    uvicorn app.main:app --port 8000

Ouvrir `http://localhost:8000/docs`, cliquer sur **Authorize**, saisir la valeur d'`API_KEY`, puis « Try it out ».
Chaque route propose des exemples prêts à l'emploi dans la liste **Examples**, dont des demandes que les
garde-fous doivent refuser.

Après une modification de `data/`, relire le corpus puis le valider : `python -m scripts.ingest --approuver`.

Sans Docker : un PostgreSQL avec l'extension `vector` suffit, à indiquer dans `DATABASE_URL`.

Erreurs : `401` clé absente ou fausse, `422` corps invalide, `502` Ollama injoignable, `503` base injoignable ou vide,
ou modèle indisponible pour les routes Nota.
Le premier appel au modèle est lent (chargement en mémoire).

## Structure

    app/api/           routes HTTP, clé d'API et assemblage des dépendances
    app/services/      logique métier : brief, recommandations, réponses, critères, Nota, garde-fous, indexation
    app/clients/       Ollama
    app/repositories/  accès à PostgreSQL/pgvector
    app/schemas/       forme des données
    app/core/          configuration, erreurs
    data/              corpus, sections validées et jeux d'évaluation
    scripts/           indexation, évaluation, export du contrat
tests_mission2/     banc de test de la mission 2, écrit pour l'ancien POST /brief (champ texte)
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
