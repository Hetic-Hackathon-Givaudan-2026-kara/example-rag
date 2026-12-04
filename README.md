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

## Lancer le Swagger

### Ce qu'il faut installer

| Outil | Pour quoi | Vérifier |
| :-- | :-- | :-- |
| Python 3.12 | le service | `python --version` |
| [Ollama](https://ollama.com) | le modèle de langage et les embeddings, en local | `ollama --version` |
| Docker | la base PostgreSQL 17 + pgvector | `docker --version` |

Sans Docker : n'importe quel PostgreSQL avec l'extension `vector` convient, à indiquer dans `DATABASE_URL`.

### Étapes (une seule fois)

1. Environnement Python :

       python -m venv .venv
       source .venv/bin/activate          # Windows : .venv\Scripts\activate
       pip install -r requirements-dev.txt

2. Configuration : copier `.env.example` en `.env` (Windows : `copy .env.example .env`), puis remplacer
   `API_KEY=changez-moi` par une valeur de votre choix. C'est la clé à saisir dans le Swagger.

3. Base de données (laisse tourner le conteneur en arrière-plan) :

       docker compose up -d

4. Modèles (Ollama doit être lancé) :

       ollama pull qwen2.5:3b
       ollama pull nomic-embed-text

5. Indexation du corpus de `data/` (quelques minutes) :

       python -m scripts.ingest

   Le script doit finir par `OK : commande = 7, fiche_produit = 80, guide = 10, reglementation = 8`.

### Lancer et tester

    uvicorn app.main:app --port 8000

1. Ouvrir `http://localhost:8000/docs`.
2. Cliquer sur **Authorize** (en haut à droite), saisir la valeur d'`API_KEY` du fichier `.env`, valider.
3. Ouvrir une route, cliquer sur **Try it out**, choisir un cas dans la liste **Examples**, puis **Execute**.

Chaque route a des exemples prêts à l'emploi, dont des demandes que les garde-fous doivent refuser.
`GET /health` ne demande pas de clé : c'est le premier test à faire. Le premier appel au modèle peut prendre
plusieurs dizaines de secondes (chargement en mémoire).

### En cas de problème

| Symptôme | Cause probable | Solution |
| :-- | :-- | :-- |
| La page `/docs` ne s'ouvre pas | service arrêté, ou port déjà pris | relancer `uvicorn`, ou changer de port (`--port 8001`) |
| `401` | clé absente ou différente de `API_KEY` | refaire **Authorize** avec la valeur du `.env` |
| `422` | corps de requête invalide | repartir d'un exemple de la liste **Examples** |
| `502` | Ollama injoignable | lancer Ollama, vérifier `OLLAMA_URL` |
| `503` « PostgreSQL injoignable » | base arrêtée | `docker compose up -d`, vérifier `DATABASE_URL` |
| `503` « Base vide » | corpus non indexé | `python -m scripts.ingest` |
| `503` sur `/nota/...` | modèle indisponible ou réponse inexploitable | vérifier `ollama list`, réessayer |
| `/health` indique moins de 105 passages | sections non validées | relire le corpus, puis `python -m scripts.ingest --approuver` |

Après une modification de `data/`, relire le corpus puis le valider : `python -m scripts.ingest --approuver`.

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
