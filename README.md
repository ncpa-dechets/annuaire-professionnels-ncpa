# Annuaire des professionnels de proximité – NCPA

Annuaire cartographique destiné aux habitants des 38 communes de Normandie-Cabourg-Pays d'Auge.
Projet indépendant, prévu pour être intégré au site de la collectivité.

**État : étape 1, le socle de données.** Il n'y a pas encore de page à consulter.

## Première mise en route

1. *Settings › Secrets and variables › Actions › New repository secret* : nom `INSEE_API_KEY`, valeur : la clé du portail API de l'Insee.
2. *Actions › Collecte et rapport de couverture › Run workflow*.
3. Le rapport s'affiche en bas de la page de l'exécution. Il ne contient que des comptages.

## Les fichiers

| Fichier | Rôle |
|---|---|
| `referentiel/categories.csv` | Les dix catégories |
| `referentiel/metiers.csv` | Les métiers, leurs catégories, leurs synonymes et la règle d'adresse (`local_public`) |
| `referentiel/naf_metiers.csv` | Le lien entre code d'activité et métier : `sur` ou `a_confirmer` |
| `referentiel/validations.csv` | Vos décisions : `ajouter` ou `retirer` un métier pour un SIRET |
| `collecte/` | Les scripts : `collecte.py` (programme principal), `fiches.py` (règles de publication), `referentiel.py`, `mesure_sources.py`. `localisation.py` et `naf2025.py` viennent de l'observatoire économique |
| `tests/` | Les vérifications automatiques |

Les tableaux de `referentiel/` s'ouvrent dans Excel. Une faute de frappe (métier ou catégorie inconnus) arrête la collecte avec un message clair.

## Règles de publication

- **Métier** : affiché seulement s'il est sûr. Les autres vont dans une liste interne à vérifier.
- **Diffusion partielle** (choix fait auprès de l'Insee) : jamais publié.
- **Entrepreneurs individuels** : adresse exacte pour les commerces, commune seule pour les métiers exercés chez le client.
  Quand le métier peut s'exercer des deux façons (coiffure, garage…), l'adresse n'apparaît que si une enseigne est déclarée.
- **Retrait** : ajouter le SIREN au secret `RETRAITS` (numéros séparés par une virgule).
- **Fiches** : jamais enregistrées dans le dépôt, pour qu'un retrait soit effectif partout.

## Tester sur son poste

```
pip install -r requirements.txt
python -m unittest discover tests
```
