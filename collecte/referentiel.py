# -*- coding: utf-8 -*-
"""
Référentiel des métiers : lecture des tableaux de referentiel/ et attribution des métiers.

Un métier est « sûr » (publiable) ou « à confirmer » (jamais affiché sans certification ou validation du service).
Les tableaux s'ouvrent dans Excel : colonnes séparées par « ; », valeurs multiples séparées par « | ».
"""
import csv
from pathlib import Path

import naf2025

DOSSIER = Path(__file__).resolve().parent.parent / "referentiel"
SUR, A_CONFIRMER = "sur", "a_confirmer"
LOCAL = ("oui", "enseigne", "non")


def _lire(nom, dossier):
    with open(dossier / nom, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f, delimiter=";")]


class Referentiel:
    def __init__(self, dossier=DOSSIER):
        self.categories = {r["categorie"]: r for r in _lire("categories.csv", dossier)}
        self.metiers = {}
        for r in _lire("metiers.csv", dossier):
            self.metiers[r["metier"]] = {**r, "categories": r["categories"].split("|"),
                                         "synonymes": [s for s in r["synonymes"].split("|") if s],
                                         "exemples": r["exemples"].strip()}
        self.naf = {}
        for r in _lire("naf_metiers.csv", dossier):
            self.naf.setdefault(r["naf"], []).append((r["metier"], r["confiance"]))
        self.sources = _lire("sources_metiers.csv", dossier)
        self.validations = _lire("validations.csv", dossier)
        self.verifier()

    def verifier(self):
        """Arrête tout si un tableau contient une référence inconnue (faute de frappe dans Excel, par exemple)."""
        erreurs = []
        for k, m in self.metiers.items():
            erreurs += [f"métier {k} : catégorie inconnue « {c} »" for c in m["categories"] if c not in self.categories]
            if m["local_public"] not in LOCAL:
                erreurs.append(f"métier {k} : local_public doit valoir oui, enseigne ou non")
        for code, liens in self.naf.items():
            for metier, confiance in liens:
                if metier not in self.metiers:
                    erreurs.append(f"code {code} : métier inconnu « {metier} »")
                if confiance not in (SUR, A_CONFIRMER):
                    erreurs.append(f"code {code} : confiance inconnue « {confiance} »")
        erreurs += [f"source {r['source']} : métier inconnu « {r['metier']} »" for r in self.sources
                    if r["metier"] not in self.metiers]
        for v in self.validations:
            if v["metier"] not in self.metiers or v["action"] not in ("ajouter", "retirer"):
                erreurs.append(f"validation {v['siret']} : métier ou action inconnus")
        if erreurs:
            raise ValueError("Référentiel incorrect :\n" + "\n".join(erreurs))

    def _liens(self, code):
        return dict(self.naf.get(code, []))

    def metiers_naf(self, periode, periodes=()):
        """{métier: confiance} d'après l'activité SIRENE, en NAF rév. 2 comme en NAF 2025."""
        code = str(periode.get("activitePrincipaleEtablissement") or "")
        nomenclature = periode.get("nomenclatureActivitePrincipaleEtablissement")
        if nomenclature == naf2025.REV2:
            return self._liens(code)
        if nomenclature not in naf2025.NAF2025:
            return {}
        anciens_possibles = naf2025.TABLE.get(code, [])
        # 1. L'ancien code de l'établissement, s'il est compatible avec le nouveau
        anciens = sorted((p for p in periodes
                          if p.get("nomenclatureActivitePrincipaleEtablissement") == naf2025.REV2
                          and p.get("activitePrincipaleEtablissement")),
                         key=lambda p: str(p.get("dateDebut") or ""), reverse=True)
        if anciens and anciens[0]["activitePrincipaleEtablissement"] in anciens_possibles:
            return self._liens(anciens[0]["activitePrincipaleEtablissement"])
        # 2. Le code NAF 2025 lui-même, s'il figure dans naf_metiers.csv
        if code in self.naf:
            return self._liens(code)
        # 3. La table de l'Insee : un métier n'est sûr que si tous les anciens codes possibles le donnent.
        #    Les nouveaux codes du commerce réunissent boutiques, marchés et vente à domicile : ils sont à confirmer.
        possibles = [self._liens(c) for c in anciens_possibles]
        return {m: SUR if all(p.get(m) == SUR for p in possibles) else A_CONFIRMER for p in possibles for m in p}

    def appliquer_validations(self, siret, metiers):
        """metiers : {métier: {"confiance", "source"}}. La décision du service l'emporte toujours."""
        for v in self.validations:
            if v["siret"].replace(" ", "") != siret:
                continue
            if v["action"] == "retirer":
                metiers.pop(v["metier"], None)
            else:
                metiers[v["metier"]] = {"confiance": SUR, "source": "Service NCPA"}
        return metiers
