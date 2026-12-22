# -*- coding: utf-8 -*-
"""
Passage à la NAF 2025 : reconversion provisoire en NAF rév. 2
=============================================================
Depuis janvier 2027, l'API SIRENE donne l'activité des établissements actifs en NAF 2025. Le site
(sections, pictogrammes, commerces de proximité, séries par année) est construit sur la NAF rév. 2 :
en attendant sa migration, chaque code NAF 2025 est ramené à un code NAF rév. 2.

Un code NAF 2025 peut correspondre à plusieurs codes NAF rév. 2. On retient, dans l'ordre :
  1. le code publié la veille pour ce SIRET ;
  2. le dernier code NAF rév. 2 de l'historique SIRENE de l'établissement ;
  3. le code le plus probable de la table.
Les deux premiers ne servent que si la table les donne pour possibles : sinon,
l'établissement a changé d'activité.

correspondance_naf2025.csv : table inversée de l'Insee (https://www.insee.fr/fr/information/8181066,
édition d'octobre 2026). Les codes possibles y sont classés par fréquence parmi les établissements du
territoire doublement codés en décembre 2026, puis par ressemblance du code et ordre de l'Insee.
S'y ajoutent, en fin de liste, les correspondances absentes de la table de l'Insee mais observées au
moins deux fois (ex. copropriétés : 81.10Z devenu 94.99Y). 46.89Y n'a pas d'équivalent selon l'Insee.
"""
import csv
from pathlib import Path

REV2 = "NAFRev2"
NAF2025 = ("NAF25", "NAF2025")       # l'Insee annonce « NAF25 »


def _charger():
    with open(Path(__file__).resolve().parent / "correspondance_naf2025.csv", encoding="utf-8") as f:
        return {r["naf2025"]: r["naf_rev2"].split(";") for r in csv.DictReader(f)}


TABLE = _charger()


def _champs(periode):
    def v(x):
        return "" if x is None or str(x) in ("None", "[ND]") else str(x).strip()
    return (v(periode.get("activitePrincipaleEtablissement")),
            v(periode.get("nomenclatureActivitePrincipaleEtablissement")))


def activite(periode, periodes=(), connu=""):
    """(code, nomenclature) de l'activité d'une période SIRENE, en NAF rév. 2 chaque fois que possible.
    periodes : historique de l'établissement ; connu : son code NAF rév. 2 publié la veille."""
    code, nomenclature = _champs(periode)
    possibles = TABLE.get(code) if nomenclature in NAF2025 else None
    if not possibles:
        return code, nomenclature        # déjà en NAF rév. 2, nomenclature plus ancienne ou code inconnu
    anciens = sorted((p for p in periodes if _champs(p)[1] == REV2 and _champs(p)[0]),
                     key=lambda p: str(p.get("dateDebut") or ""), reverse=True)
    for candidat in [connu] + [_champs(p)[0] for p in anciens[:1]]:
        if candidat in possibles:
            return candidat, REV2
    return possibles[0], REV2


def reconverti(e):
    """Vrai si l'établissement est actif et codé en NAF 2025 dans SIRENE."""
    p = next((x for x in e.get("periodesEtablissement") or [] if not x.get("dateFin")), {})
    return p.get("etatAdministratifEtablissement") == "A" and _champs(p)[1] in NAF2025
