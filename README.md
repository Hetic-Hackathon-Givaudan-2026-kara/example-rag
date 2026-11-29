# Service IA : plateforme de commande intelligente

Service Python / FastAPI du projet « plateforme de commande intelligente » (Givaudan AI Challenge 2026, thématique 02,
équipe Wintchers, groupe 9). Il transforme la demande d'un client B2B, écrite avec ses mots, en critères structurés
(le « brief ») grâce à un modèle de langage local. Données fictives uniquement. L'interface et les commandes sont dans
le dépôt `hackathon-app`.

## Ce qui est réel, ce qui ne l'est pas

| Fonction | État |
| :-- | :-- |
| `GET /health` | Réel |
| `POST /brief` : extraction des critères par Qwen 2.5 1,5B (Ollama) | Réel, avec un contrôle de traçabilité côté serveur |
| Mode démo `LLM_MODE=fake` (faux modèle à mots-clés) | Simulé, signalé par l'en-tête `X-LLM-Mode: fake` |
| Questions de précision (`/questions`, carte #16) | Pas encore dans ce dépôt |
| Catalogue et recommandation (`/recommend`, cartes #15 et #17) | Pas encore dans ce dépôt |
| Relais vers un expert, e-mails, prix, délais | Simulés ou hors périmètre |

## Démarrage rapide

Prérequis : Python 3.12.

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt
    cp .env.example .env

Sans Ollama (faux modèle) :

    LLM_MODE=fake uvicorn app.main:app --port 8000

Avec Ollama (mode réel) :

    ollama pull qwen2.5:1.5b-instruct-q4_K_M
    ollama pull nomic-embed-text
    uvicorn app.main:app --port 8000

Un essai :

    curl -s -X POST localhost:8000/brief -H "Content-Type: application/json" \
      -d '{"texte": "Un arôme fruits rouges naturel pour ma boisson protéinée"}'

Documentation interactive : `http://localhost:8000/docs`. Contrat d'API : `openapi.yaml`.
Le chargement des modèles prend 85 à 111 s au démarrage sur la machine de développement : il se fait en arrière-plan.

## Mesures (machine de 8 Go, 4 cœurs, sans GPU)

- Premier appel à froid : 85 à 111 s (chargement du modèle).
- Un brief à chaud : médiane 9,2 s, de 5,9 à 22,1 s (7 essais). La cible initiale de 3 s n'est pas atteinte.
- Qualité : sur 4 demandes, le modèle seul a rempli un champ non dit dans 3 cas ; le contrôle côté serveur les a écartés.
  Premier essai, pas une évaluation. Détails : `docs/branches/01-ollama-qwen-setup.md` et `03-brief-route.md`.

## Structure

    app/api/        routes HTTP et assemblage des dépendances
    app/services/   logique métier : extraction du brief, contrôle de traçabilité
    app/clients/    Ollama et faux modèle
    app/repositories/  accès à ChromaDB
    app/schemas/    forme des données
    app/core/       configuration, erreurs, journalisation
    docs/           architecture, conventions, une note par branche
    schema/         schéma JSON du brief et exemples
    scripts/        exports du schéma et du contrat

## Qualité

    ruff check .
    mypy
    pytest

La CI (GitHub Actions) lance ces trois contrôles à chaque push.

## Documentation

- `docs/architecture.md` : couches et règles de dépendance
- `CONTRIBUTING.md` : branches, commits, pull requests, ajouter une route
- `docs/branches/` : décisions et mesures de chaque branche

## Origine et licence

Le projet est parti de l'exemple de RAG de `hmicn/example-rag`, conservé sous le tag `example-rag-original`.
Licence : non définie à ce jour, à décider par l'équipe.
