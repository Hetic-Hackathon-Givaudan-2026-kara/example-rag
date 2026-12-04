# Branche 05 : garde-fous et routes Nota

## Objectif
Aligner ce service sur le dossier `ia/` de `hackathon-app` (branche locale `feature/garde-fous-ia`), pour tester
toutes ses routes dans le Swagger.

## Ce qui est ajouté
- Routes `POST /nota/understand`, `/nota/suggest`, `/nota/synthesis` et `GET /security/events`.
- Garde-fous en quatre barrières : sections validées, détection des secrets et consignes cachées, analyse de la
  demande (manipulation, confidentiel, action), relecture de la sortie. Journal `logs/securite.jsonl`.
- `/answer` : faits lus dans les fiches (prix, minimum de commande, allergènes), température 0.
- `/brief` : lecture du besoin par le modèle complétée par des listes, champ `a_clarifier` pour les contradictions.
- `/match` : ne recommande rien sans produit ni goût, ni avant qu'une contradiction soit levée.
- Exemples prêts à l'emploi dans le Swagger (documentation seulement, schémas inchangés).

## Décisions
- Branche partie de `develop`, avec le report de `feature/routes-ia` fusionné : il n'avait pas été intégré.
- `app/services/volume.py` et ses tests sont retirés : ils corrigeaient l'ancien `/brief`, remplacé.
  `tests_mission2/` est gardé tel quel comme trace ; il appelle l'ancien format.
- Les tables Nota de l'application (`004-nota.sql`, `005-accords.sql`) ne sont pas reprises : les routes Nota
  reçoivent leur vocabulaire dans la requête et n'utilisent pas la base.
- Une panne du modèle sur les routes Nota répond 503, comme dans `ia/`.

## Vérification du report
Les deux services ont été lancés sur la même base (105 passages, tous validés) et le même Ollama, avec 27 appels
couvrant les 11 routes : mêmes codes HTTP, 24 réponses identiques. Pour les 3 autres, les requêtes envoyées à Ollama
sont identiques et, rejouées une à une, les réponses aussi : l'écart venait des deux serveurs appelant Ollama en
même temps. Prompts et règles comparés caractère par caractère avec `ia/`.

## Limites
- Défaut repris de `ia/` sans le corriger : un prix écrit « 2 €/kg » n'est pas corrigé par la fiche, car le
  symbole € disparaît à la normalisation (« 2 euros le kilo » l'est).
- `docker-compose.yml` n'a pas été exécuté.
