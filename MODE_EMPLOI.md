# Mode d'emploi

Tout se fait sur le site GitHub, sans rien installer. Pour modifier un fichier : l'ouvrir, cliquer sur le crayon, puis *Commit changes*.
Les changements apparaissent à la mise en ligne suivante.

## Au quotidien

| Demande | Que faire |
|---|---|
| Un professionnel veut être **retiré** | *Settings › Secrets and variables › Actions*, secret `RETRAITS` : ressaisir **tous** les SIREN (9 chiffres) déjà retirés plus le nouveau, séparés par une virgule. GitHub ne réaffiche pas un secret : garder la liste dans un endroit protégé du service. Relancer aussitôt la mise en ligne, si la démo est en ligne. |
| Un métier est **faux ou manquant** | Dans `referentiel/validations.csv`, ajouter une ligne `siret;metier;action;date;commentaire`, avec `ajouter` ou `retirer`. Ne pas y écrire d'information personnelle. |
| Une **adresse** ou un nom est faux | Le professionnel corrige auprès de l'Insee (ou de l'ADEME, d'OpenStreetMap : la source est écrite sur la fiche). |
| Une recherche ne trouve pas le bon métier | Dans `referentiel/metiers.csv`, ajouter le mot dans la colonne `synonymes`. |
| Changer les exemples affichés sous un métier | Dans `referentiel/metiers.csv`, modifier la colonne `exemples`. |

## Contrôle mensuel des fiches

Le 2 de chaque mois, un script relit toutes les fiches et prépare une liste de points à vérifier. Il ne corrige rien lui-même.

**À faire une fois :** *Settings › Secrets and variables › Actions › New repository secret*, nom `CONTROLE_MOT_DE_PASSE`, valeur : une phrase d'au moins 12 caractères, longue et unique. Sans elle, seuls des nombres sont affichés. Le dépôt étant public, c'est cette phrase qui protège le rapport.

**Chaque mois :**
1. *Actions › Contrôle mensuel des fiches*, ouvrir la dernière exécution. Pour un contrôle immédiat : *Run workflow*.
2. En bas, télécharger *controle-des-fiches*, ouvrir le zip, double-cliquer sur `controle.html` et saisir le mot de passe.
3. Traiter d'abord « À vérifier en premier », puis appeler les 30 fiches tirées au sort. Si 3 fiches sur 30 sont fausses, on peut estimer à environ 10 % les erreurs dans les fiches sans alerte.

| Constat | Suite à donner |
|---|---|
| L'activité a cessé | Ajouter le SIREN au secret `RETRAITS`. L'entreprise doit aussi déclarer sa cessation sur le guichet unique (formalites.entreprises.gouv.fr). |
| Le métier est faux ou manquant | Une ligne dans `referentiel/validations.csv`. |
| Le téléphone ou le site est faux | Correction auprès de la source écrite sur la fiche. |

Ce que le script vérifie : annonces légales (radiations, liquidations), sites internet, téléphones, doublons, certifications. Un établissement fermé dans SIRENE disparaît déjà à chaque collecte. Ce qu'il ne peut pas savoir : si le professionnel exerce vraiment, ses prestations exactes, sa disponibilité.

## Démo en ligne

- **Une seule fois :** *Settings › Pages › Source*, choisir *GitHub Actions*.
- **Mettre en ligne** : *Actions › Démo en ligne › Run workflow*, choisir « mettre en ligne ». Une dizaine de minutes.
- **Retirer** : même endroit, choisir « retirer ». Une minute environ. Une page « hors ligne » remplace l'annuaire.
- La démo ne se met jamais en ligne toute seule, et les fiches ne sont pas enregistrées dans le dépôt.
- `site/js/config.js` : `bandeau` (message en haut de la page), `contact` (courriel, visible par tous), `delegue` (délégué à la protection des données).
- **Intégrer au site de la collectivité** : donner au prestataire le contenu de `integration/code-a-coller.html`.

Avant l'ouverture officielle :
1. Indiquer un courriel dans `contact`, pour les demandes de correction et de retrait.
2. Faire relire `site/informations.html` par le délégué à la protection des données.
3. Traiter le premier rapport de contrôle.
4. Vider `bandeau` et retirer la ligne `noindex` de `site/index.html` et `site/informations.html`, pour que Google puisse trouver la page.

## Surveiller

- GitHub suspend les tâches planifiées d'un dépôt public sans modification depuis 60 jours. Il prévient par courriel : cliquer alors sur *Enable workflow* dans *Actions*.
- GitHub envoie un courriel si une mise à jour échoue. La page en ligne reste alors celle de la veille.
- Si une source est en panne, sa dernière lecture est reprise pendant 15 jours. Le rapport de l'exécution l'indique.
- **Janvier 2027** : l'Insee change de codes d'activité. Vérifier les nombres du rapport après les premières collectes.
