# Architecture du service IA

Service Python / FastAPI en couches (ADR-05). Chaque dossier a un seul métier : on le reconnaît à ce qu'il touche.

| Dossier | Métier | Parle à | État |
| :-- | :-- | :-- | :-- |
| `app/core/` | Configuration (`.env`, variables d'environnement) | rien | présent |
| `app/clients/` | Appels à un programme externe (Ollama) | Ollama | présent |
| `app/repositories/` | Accès à la base vectorielle | ChromaDB | présent |
| `app/schemas/` | Forme des données qui entrent et sortent de l'API | rien | présent |
| `app/services/` | Logique métier : enchaîner les étapes, garde-fous | clients, repositories | présent |
| `app/api/routers/` | Routes HTTP : reçoit, appelle un service, renvoie | services | présent |

## Règle de dépendance

`routers` → `services` → `clients` / `repositories` → `core`.
Une couche n'appelle jamais une couche située « au-dessus » d'elle. Un router n'appelle ni Chroma ni Ollama directement.

**Exception unique :** `app/api/deps.py` assemble les dépendances. C'est le seul endroit qui choisit entre le client
Ollama et le faux modèle (selon `LLM_MODE`). Les routers et les services ne connaissent que le contrat `ChatClient`.

## Pourquoi cette séparation

- On teste une couche avec un faux à la place de la suivante (faux Ollama, base Chroma temporaire).
- Changer de modèle ne touche que `clients/`, changer de base ne touche que `repositories/`.
- Chaque personne travaille sur des fichiers différents, donc moins de conflits Git.

## Code d'origine

L'exemple du professeur (`hmicn/example-rag`) est conservé sous le tag `example-rag-original`
(`git show example-rag-original:ingest.py`). L'ingestion du catalogue se refait avec `OllamaClient.embed_documents`,
puis `CatalogRepository.reset()` et `upsert()`.