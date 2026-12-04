# Contribuer au service IA

## Zones de responsabilité
- `app/`, `tests/`, `scripts/`, `schema/` et `openapi.yaml` : zone Data (service IA). Le front consomme l'API et ne
  contient aucune logique IA.
- Un besoin dans la zone d'un autre devient une issue, pas une modification directe.
- Le contrat `openapi.yaml` est validé par Data et Dev (voir `.github/CODEOWNERS`).

## Branches et commits
- `main` : version stable. `develop` : intégration. Une tâche = une branche `feature/nom-court` créée depuis `develop`.
- Commits au format `type: description` : feat, fix, refactor, test, docs, chore, ci. Un commit exprime une seule idée.
- Après chaque commit : `ruff check .`, `mypy` et `pytest` passent.

## Pull requests
- Ouvrir une Draft PR dès le premier commit, vers `develop` du dépôt de l'organisation. Dans un fork, GitHub propose par
  défaut le dépôt d'origine : utiliser l'adresse `.../compare/develop...ma-branche`.
- Passer en « Ready for review » quand la CI est verte. Une relecture avant fusion, avec « Create a merge commit ».
- Référencer la carte par son nom complet : `Refs organisation/dépôt#numéro`.
- Ajouter une note de branche `docs/branches/NN-nom.md` : objectif, décisions (« j'ai pris X parce que Y »), comment
  tester, limites.

## Ajouter une route
1. Les schémas dans `app/schemas/`.
2. La logique dans `app/services/`.
3. La route dans `app/api/routers/`, puis l'inclure dans `app/main.py`.
4. Les tests dans `tests/unit/`.
5. `python -m scripts.export_openapi`, puis commiter `openapi.yaml` (un test échoue s'il n'est pas à jour).

Un router n'appelle jamais Ollama ni la base : il passe par un service. Seul `app/api/deps.py` assemble les clients.

## Règles de qualité
- Les chiffres cités par le modèle doivent figurer dans les sources (`is_grounded`, `app/services/text.py`).
- Une section de `data/` n'entre dans l'index qu'après relecture humaine : `python -m scripts.ingest --approuver`.
- Aucun prix ni délai inventé (ceux de `data/` sont fictifs), aucune donnée réelle, aucun secret dans le dépôt (`.env` est ignoré par Git).
- Une mesure se note avec ses conditions : machine, modèle, nombre d'essais.
