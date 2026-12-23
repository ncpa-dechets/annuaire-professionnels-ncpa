# Annuaire des professionnels de proximité – NCPA

Annuaire cartographique destiné aux habitants des 38 communes de Normandie-Cabourg-Pays d'Auge.
Projet indépendant, prévu pour être intégré au site de la collectivité.

**État : démonstration.** Elle se met en ligne et se retire à la demande : https://ncpa-dechets.github.io/annuaire-professionnels-ncpa/. Au quotidien, suivre [MODE_EMPLOI.md](MODE_EMPLOI.md).

## Première mise en route

1. *Settings › Secrets and variables › Actions › New repository secret* : nom `INSEE_API_KEY`, valeur : la clé du portail API de l'Insee.
2. *Actions › Collecte et rapport de couverture › Run workflow*.
3. Le rapport s'affiche en bas de la page de l'exécution. Il ne contient que des comptages.

## Essayer la page

**Avec des professionnels fictifs**, sur son poste : voir « Tester sur son poste ».

**Avec les vraies fiches**, si le dépôt est privé :

1. *Actions › Collecte et rapport de couverture*, ouvrir la dernière exécution réussie.
2. En bas, télécharger *page-d-essai*, ouvrir le fichier zip, puis double-cliquer sur `essai.html`.

Ce fichier contient toutes les fiches : ne pas le diffuser avant l'ouverture officielle.

## Les fichiers

| Fichier | Rôle |
|---|---|
| `referentiel/categories.csv` | Les dix catégories |
| `referentiel/metiers.csv` | Les métiers, leurs catégories, leurs synonymes, des exemples de besoins et la règle d'adresse (`local_public`) |
| `referentiel/naf_metiers.csv` | Le lien entre code d'activité et métier : `sur` ou `a_confirmer` |
| `referentiel/sources_metiers.csv` | Le lien entre les certifications ou services de l'ADEME et les métiers |
| `referentiel/validations.csv` | Vos décisions : `ajouter` ou `retirer` un métier pour un SIRET |
| `collecte/` | Les scripts : `collecte.py` (programme principal), `fiches.py` (règles de publication), `sources.py` (ADEME, Agence Bio, OpenStreetMap), `referentiel.py`. `localisation.py` et `naf2025.py` viennent de l'observatoire économique |
| `site/` | La page. Réglages dans `js/config.js`, couleurs en haut de `css/style.css` |
| `publication/exporter.py` | Assemble la page et les seules informations publiables dans `public/` |
| `controle/` | Contrôle mensuel des fiches et rapport chiffré |
| `demo/` | Fiches fictives pour les essais |
| `tests/` | Les vérifications automatiques |

Les tableaux de `referentiel/` s'ouvrent dans Excel. Une faute de frappe (métier ou catégorie inconnus) arrête la collecte avec un message clair.

## Règles de publication

- **Métier** : affiché seulement s'il est sûr. Les autres vont dans une liste interne à vérifier.
- **Diffusion partielle** (choix fait auprès de l'Insee) : jamais publié.
- **Entrepreneurs individuels** : adresse exacte pour les commerces, commune seule pour les métiers exercés chez le client.
  Quand le métier peut s'exercer des deux façons (coiffure, garage…), l'adresse n'apparaît que si une enseigne est déclarée.
- **Retrait** : ajouter le SIREN au secret `RETRAITS` (numéros séparés par une virgule).
- **Fiches** : jamais enregistrées dans le dépôt, pour qu'un retrait soit effectif partout.

## Les sources

- **ADEME, RGE** : qualifications en cours de validité, téléphone et site.
- **ADEME, économie circulaire** : réparation, occasion et réemploi. Source à citer : « Que faire de mes objets & déchets - ADEME », avec la paternité gardée dans chaque fiche.
- **Agence Bio** : certification biologique. Elle ne prouve pas la vente directe, qui reste à confirmer.
- **OpenStreetMap** : horaires, téléphone et site, dans un fichier séparé (`osm.json`) sous licence ODbL.

Un professionnel est reconnu par son SIRET, sinon par son nom et son adresse. En cas de doute, il va dans une liste à vérifier.
Les courriels ne sont ni publiés ni conservés.

## Les listes à vérifier

Sur la page d'une exécution de la collecte, le fichier *annuaire* (à télécharger, gardé 7 jours) contient `a_verifier.csv` et
`a_verifier_sources.csv`. Pour confirmer un métier, ajouter une ligne dans `referentiel/validations.csv`.
Ces listes sont réservées aux membres du dépôt : elles ne sont plus jointes dès que le dépôt est public.

## Tester sur son poste

```
pip install -r requirements.txt
python -m unittest discover tests
node --test tests/recherche.test.js
python demo/generer.py
python publication/exporter.py --data demo/data --fichier-unique
```

La dernière ligne crée `essai.html`, avec des fiches fictives.

## Adresses utiles de la page

- `#vue=domaine&cat=habitat` : page d'un domaine, avec ses métiers.
- `#cat=habitat`, `#cat=habitat&metier=plombier`, `#metier=plombier&ou=14225` : liens directs vers un domaine, un métier, une commune (code Insee).
- `?integre=1` : masque le titre, pour l'affichage dans une page du site.
