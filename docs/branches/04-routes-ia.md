# Branche 04 : routes du service IA de l'application

## Objectif
Exposer ici les mêmes routes que le dossier `ia/` de `hackathon-app`, pour les tester dans le Swagger.

## Décisions
- J'ai repris le code de `ia/` dans les couches `app/` parce que le contrôle doit porter sur ce que l'application utilise.
- ChromaDB est remplacé par PostgreSQL/pgvector, et Qwen 1,5B par `qwen2.5:3b`, comme dans `ia/`.
- J'ai retiré l'ancien `/brief` (`{"texte": ...}`), le mode `LLM_MODE=fake` et `schema/`, absents de `ia/`.
- La clé `x-api-key` est déclarée comme schéma de sécurité, pour avoir le bouton « Authorize » dans le Swagger.
- `GET /health` a un schéma de réponse typé (mêmes champs).
- Non repris : la table `flavors` et le schéma de commande (utilisés par l'API Express), `demo.py` (passe par Express),
  les générateurs du catalogue.

## Comment tester
Voir le README. Contrôles : `ruff check .`, `mypy`, `pytest`.

## Vérification du report
Les deux services ont été lancés sur la même base (105 passages) et le même Ollama, avec 11 appels : mêmes codes HTTP,
9 réponses identiques. Les 2 autres diffèrent par le texte rédigé par le modèle ; les requêtes envoyées à Ollama
par les deux services sont identiques (vérifié sur `/match`, `/answer`, `/brief`, `/criteria`).

## Limites
- `docker-compose.yml` n'a pas été exécuté.
- Le corpus est simulé ; prix, volumes et délais sont fictifs.
