# Mode d'emploi

Tout se fait sur le site GitHub, sans rien installer. Pour modifier un fichier : l'ouvrir, cliquer sur le crayon, puis *Commit changes*.
Les changements apparaissent à la mise à jour suivante. Pour ne pas attendre la nuit : *Actions › Collecte et rapport de couverture › Run workflow*.

## Au quotidien

| Demande | Que faire |
|---|---|
| Un professionnel veut être **retiré** | *Settings › Secrets and variables › Actions*, secret `RETRAITS` : ressaisir **tous** les SIREN (9 chiffres) déjà retirés plus le nouveau, séparés par une virgule. GitHub ne réaffiche pas un secret : garder la liste dans un endroit protégé du service. Relancer la collecte aussitôt. |
| Un métier est **faux ou manquant** | Dans `referentiel/validations.csv`, ajouter une ligne `siret;metier;action;date;commentaire`, avec `ajouter` ou `retirer`. Ne pas y écrire d'information personnelle. |
| Une **adresse** ou un nom est faux | Le professionnel corrige auprès de l'Insee (ou de l'ADEME, d'OpenStreetMap : la source est écrite sur la fiche). |
| Une recherche ne trouve pas le bon métier | Dans `referentiel/metiers.csv`, ajouter le mot dans la colonne `synonymes`. |

## Mise en ligne

1. Obtenir l'avis du délégué à la protection des données, sur la page `site/informations.html` en particulier.
2. Compléter `contact` et `delegue` dans `site/js/config.js`. Sans eux, la mise en ligne s'arrête.
3. Choisir l'hébergement. GitHub Pages est gratuit si le dépôt est public ; les fiches n'y sont jamais enregistrées, mais les réglages et le référentiel deviennent visibles. Avant de le rendre public, supprimer les anciennes exécutions, dont les fichiers joints contiennent des fiches et des listes internes.
4. *Settings › Pages › Source* : choisir *GitHub Actions*.
5. *Settings › Secrets and variables › Actions › Variables* : créer `PUBLICATION` avec la valeur `oui`. La page se met alors à jour chaque nuit. Pour tout suspendre, remplacer par `non` ; pour retirer la page en ligne, *Settings › Pages › Unpublish site*.
6. Donner au prestataire du site le contenu de `integration/code-a-coller.html`.

## Surveiller

- GitHub envoie un courriel si une mise à jour échoue. La page en ligne reste alors celle de la veille.
- Si une source est en panne, sa dernière lecture est reprise pendant 15 jours. Le rapport de l'exécution l'indique.
- **Janvier 2027** : l'Insee change de codes d'activité. Vérifier les nombres du rapport après les premières collectes.
