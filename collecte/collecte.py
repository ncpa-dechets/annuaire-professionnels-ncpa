# -*- coding: utf-8 -*-
"""
Collecte de l'annuaire des professionnels de proximité.
    INSEE_API_KEY=xxxx python collecte/collecte.py

Écrit dans data/ (jamais enregistré dans l'historique du dépôt) :
  professionnels.json   fiches publiables
  a_verifier.csv        métiers à confirmer par le service (interne)
  rapport.json et rapport.md   comptages, sans aucun nom
"""
import collections
import csv
import datetime
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests

from fiches import creer_fiche, motif_exclusion, v
from localisation import localiser
from referentiel import Referentiel

EPCI = "200065563"            # Normandie-Cabourg-Pays d'Auge
NB_COMMUNES = 38
MINIMUM = 500                 # en deçà, la collecte est jugée incomplète et rien n'est écrit
DATA = Path(__file__).resolve().parent.parent / "data"
API_SIRENE = "https://api.insee.fr/api-sirene/3.11/siret"
API_GEO = "https://geo.api.gouv.fr/communes"


def log(m):
    print(m, flush=True)


def communes_epci():
    r = requests.get(API_GEO, params={"codeEpci": EPCI, "format": "geojson", "geometry": "contour",
                                      "fields": "nom,code,codesPostaux,centre"}, timeout=60)
    r.raise_for_status()
    gj = r.json()
    if len(gj.get("features") or []) != NB_COMMUNES:
        raise SystemExit(f"{len(gj.get('features') or [])} communes reçues au lieu de {NB_COMMUNES}.")
    return gj


class Sirene:
    """Client de l'API SIRENE, dans la limite de 30 requêtes par minute."""

    def __init__(self, cle):
        self.s = requests.Session()
        self.s.headers.update({"X-INSEE-Api-Key-Integration": cle, "Accept": "application/json"})
        self.dernier = 0.0

    def get(self, params):
        for _ in range(6):
            time.sleep(max(0, 2.1 - (time.time() - self.dernier)))
            self.dernier = time.time()
            try:
                r = self.s.get(API_SIRENE, params=params, timeout=120)
            except requests.RequestException:
                time.sleep(10)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return {}
            if r.status_code in (401, 403):
                raise SystemExit("Clé API SIRENE refusée (vérifier le secret INSEE_API_KEY).")
            time.sleep(61 if r.status_code == 429 else 15)
        raise SystemExit("L'API SIRENE ne répond pas, collecte interrompue.")

    def etablissements(self, code):
        q = f"codeCommuneEtablissement:{code} AND periode(etatAdministratifEtablissement:A)"
        curseur = "*"
        while True:
            d = self.get({"q": q, "nombre": 1000, "curseur": curseur})
            lot, suivant = d.get("etablissements") or [], (d.get("header") or {}).get("curseurSuivant")
            yield from lot
            if not lot or not suivant or suivant == curseur:
                return
            curseur = suivant


def construire(etablissements, ref, communes, retraits=frozenset()):
    """(fiches, à vérifier, motifs d'exclusion). Un SIRET n'apparaît qu'une fois."""
    fiches, a_verifier, exclus = {}, [], collections.Counter()
    for e in etablissements:
        motif = motif_exclusion(e, retraits)
        if motif:
            exclus[motif] += 1
            continue
        fiche, a_confirmer = creer_fiche(e, ref, communes)
        siret = v(e.get("siret"))
        a_verifier += [{"siret": siret, "metier": m, "code_commune": v((e.get("adresseEtablissement") or {}).get("codeCommuneEtablissement"))}
                       for m in a_confirmer]
        if fiche:
            fiches[siret] = fiche
        elif not a_confirmer:
            exclus["hors catégories"] += 1
    return list(fiches.values()), a_verifier, exclus


def placer(fiches, gj):
    """Position exacte des adresses publiables ; centre de la commune, sans autre indication, pour les autres."""
    centres = {f["properties"]["code"]: f["properties"].get("centre") for f in gj["features"]}
    exactes = [f for f in fiches if f["position"] == "adresse"]
    if exactes:
        colonnes = ["siret", "nom", "adresse", "complement_adresse", "code_postal", "commune", "code_commune", "_x", "_y"]
        cache = DATA / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        df = localiser(pd.DataFrame([{c: f[c] for c in colonnes} for f in exactes]), gj, cache)
        for f, r in zip(exactes, df.to_dict("records")):
            f["precision"] = r["precision"]
            if r["precision"]:
                f["lat"], f["lon"] = round(float(r["lat"]), 6), round(float(r["lon"]), 6)
                f["sources"]["position"] = r["localisation"]
    for f in fiches:
        f.pop("_x", None)
        f.pop("_y", None)
        if "lat" not in f:
            f["position"] = "commune"          # le centre n'est jamais présenté comme une adresse
            c = centres.get(f["code_commune"])
            if c:
                f["lon"], f["lat"] = (round(x, 4) for x in c["coordinates"])


def rapport(fiches, a_verifier, exclus, ref, jour):
    par_cat = {}
    for c, r in ref.categories.items():
        l = [f for f in fiches if any(c in ref.metiers[m]["categories"] for m in f["metiers"])]
        par_cat[r["libelle"]] = {"fiches": len(l), "entrepreneurs_individuels": sum(f["ei"] for f in l),
                                 "communes": len({f["code_commune"] for f in l})}
    return {"date": jour, "fiches": len(fiches), "entrepreneurs_individuels": sum(f["ei"] for f in fiches),
            "adresse_exacte": sum(f["position"] == "adresse" for f in fiches),
            "metiers_a_confirmer": len(a_verifier), "exclus": dict(exclus), "categories": par_cat}


def en_markdown(r):
    lignes = [f"# Rapport de collecte du {r['date']}", "",
              f"- {r['fiches']} fiches, dont {r['entrepreneurs_individuels']} entrepreneurs individuels",
              f"- {r['adresse_exacte']} avec une adresse exacte, les autres à la commune",
              f"- {r['metiers_a_confirmer']} métiers à confirmer, non publiés"]
    lignes += [f"- exclus, {k} : {n}" for k, n in r["exclus"].items()]
    lignes += ["", "| Catégorie | Fiches | dont entrepreneurs individuels | Communes |", "|---|---|---|---|"]
    lignes += [f"| {c} | {x['fiches']} | {x['entrepreneurs_individuels']} | {x['communes']} |" for c, x in r["categories"].items()]
    return "\n".join(lignes) + "\n"


def main():
    cle = os.environ.get("INSEE_API_KEY", "").strip()
    if not cle:
        raise SystemExit("Variable INSEE_API_KEY absente (clé de l'API SIRENE).")
    retraits = frozenset(os.environ.get("RETRAITS", "").replace(",", " ").split())
    ref, gj = Referentiel(), communes_epci()
    communes = {f["properties"]["code"]: f["properties"]["nom"] for f in gj["features"]}
    api = Sirene(cle)
    bruts = (e for code in sorted(communes) for e in api.etablissements(code))
    fiches, a_verifier, exclus = construire(bruts, ref, communes, retraits)
    if len(fiches) < MINIMUM:
        raise SystemExit(f"Seulement {len(fiches)} fiches : collecte jugée incomplète, rien n'est écrit.")
    placer(fiches, gj)
    jour = datetime.date.today().isoformat()
    DATA.mkdir(exist_ok=True)
    r = rapport(fiches, a_verifier, exclus, ref, jour)
    (DATA / "professionnels.json").write_text(json.dumps({"date": jour, "fiches": fiches}, ensure_ascii=False), encoding="utf-8")
    (DATA / "communes.geojson").write_text(json.dumps(gj, ensure_ascii=False), encoding="utf-8")
    (DATA / "rapport.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "rapport.md").write_text(en_markdown(r), encoding="utf-8")
    with open(DATA / "a_verifier.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["siret", "metier", "code_commune"], delimiter=";")
        w.writeheader()
        w.writerows(a_verifier)
    log(en_markdown(r))


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        log(f"ARRÊT : {e}")
        sys.exit(1)
