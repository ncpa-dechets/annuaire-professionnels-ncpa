# -*- coding: utf-8 -*-
"""
Collecte de l'annuaire des professionnels de proximité.
    INSEE_API_KEY=xxxx python collecte/collecte.py

Écrit dans data/ (jamais enregistré dans l'historique du dépôt) :
  professionnels.json   fiches publiables
  osm.json              compléments OpenStreetMap, à part (licence ODbL)
  a_verifier.csv        métiers à confirmer par le service (interne)
  a_verifier_sources.csv   professionnels d'autres sources non reconnus dans SIRENE (interne)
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

import sources
from fiches import creer_fiche, metiers_sirene, motif_exclusion, noms, v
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
    for f in gj["features"]:                    # l'API ne donne pas le centre quand on demande les contours
        f["properties"].setdefault("centre", centre(f["geometry"]))
    return gj


def centre(geometrie):
    """Centre de gravité du plus grand polygone de la commune."""
    polygones = [geometrie["coordinates"]] if geometrie["type"] == "Polygon" else geometrie["coordinates"]
    meilleur = None
    for tour in (p[0] for p in polygones):
        x0, y0 = tour[0]                        # calcul autour du premier point, pour rester précis
        a = cx = cy = 0
        for (x1, y1), (x2, y2) in zip(tour, tour[1:]):
            x1, y1, x2, y2 = x1 - x0, y1 - y0, x2 - x0, y2 - y0
            k = x1 * y2 - x2 * y1
            a, cx, cy = a + k, cx + (x1 + x2) * k, cy + (y1 + y2) * k
        if a and (meilleur is None or abs(a) > meilleur[0]):
            meilleur = (abs(a), x0 + cx / (3 * a), y0 + cy / (3 * a))
    return {"type": "Point", "coordinates": [round(meilleur[1], 5), round(meilleur[2], 5)]}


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


def trier(etablissements, retraits=frozenset()):
    """(établissements publiables par SIRET, SIRET refusés, motifs d'exclusion)."""
    gardes, refuses, exclus = {}, set(), collections.Counter()
    for e in etablissements:
        siret, motif = v(e.get("siret")), motif_exclusion(e, retraits)
        if motif:
            exclus[motif] += 1
            refuses.add(siret)
        else:
            gardes[siret] = e
    return gardes, refuses - set(gardes), exclus


def construire(gardes, ref, communes, enrichissements=None):
    """(fiches, à vérifier). Une certification peut confirmer un métier que le code d'activité ne donne pas."""
    fiches, a_verifier = [], []
    for siret, e in gardes.items():
        plus = (enrichissements or {}).get(siret, {})
        metiers = metiers_sirene(e, ref)
        for m, source in plus.get("metiers", {}).items():
            if metiers.get(m, {}).get("confiance") != "sur":
                metiers[m] = {"confiance": "sur", "source": source}
        ref.appliquer_validations(siret, metiers)          # la décision du service l'emporte aussi sur ces sources
        fiche = creer_fiche(e, metiers, ref, communes)
        if fiche:
            for cle in ("certifications", "contacts"):
                if plus.get(cle):
                    fiche[cle] = plus[cle]
            fiches.append(fiche)
        code = v((e.get("adresseEtablissement") or {}).get("codeCommuneEtablissement"))
        a_verifier += [{"siret": siret, "nom": (noms(e) or [""])[0], "commune": communes.get(code, ""), "metier": m,
                        "deja_dans_annuaire": "oui" if fiche else "non"}
                       for m, x in metiers.items() if x["confiance"] != "sur"]
    a_verifier.sort(key=lambda x: (x["deja_dans_annuaire"], x["metier"], x["commune"]))
    return fiches, a_verifier


def controler(fiches, ref, refuses):
    """Dernier contrôle avant écriture : toute anomalie arrête la collecte, rien n'est publié."""
    erreurs, vus = [], set()
    for f in fiches:
        if f["siret"] in vus or f["siret"] in refuses:
            erreurs.append("SIRET en double ou refusé")
        vus.add(f["siret"])
        if f["ei"] and any(ref.metiers[m]["local_public"] == "non" for m in f["metiers"]) and (f.get("adresse") or f["position"] != "commune"):
            erreurs.append("adresse d'un entrepreneur individuel exerçant chez le client")
        if any(k.startswith("_") for k in f):
            erreurs.append("donnée de travail non retirée")
        if not f["commune"]:
            erreurs.append("commune absente")
    if erreurs:
        raise SystemExit("Contrôle qualité : " + ", ".join(f"{k} ({n})" for k, n in collections.Counter(erreurs).items()))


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
            f["lon"], f["lat"] = (round(x, 4) for x in centres[f["code_commune"]]["coordinates"])


def rapport(fiches, a_verifier, exclus, ref, jour, bilan=None):
    par_cat = {}
    for c, r in ref.categories.items():
        l = [f for f in fiches if any(c in ref.metiers[m]["categories"] for m in f["metiers"])]
        par_cat[r["libelle"]] = {"fiches": len(l), "entrepreneurs_individuels": sum(f["ei"] for f in l),
                                 "communes": len({f["code_commune"] for f in l})}
    return {"date": jour, "fiches": len(fiches), "entrepreneurs_individuels": sum(f["ei"] for f in fiches),
            "adresse_exacte": sum(f["position"] == "adresse" for f in fiches),
            "metiers_a_confirmer": len(a_verifier), "exclus": dict(exclus), "categories": par_cat,
            "certifies": sum(bool(f.get("certifications")) for f in fiches),
            "avec_telephone_ou_site": sum(bool(f.get("contacts")) for f in fiches),
            "metiers": dict(collections.Counter(m for f in fiches for m in f["metiers"]).most_common()),
            "sources": bilan or {}}


def en_markdown(r):
    lignes = [f"# Rapport de collecte du {r['date']}", "",
              f"- {r['fiches']} fiches, dont {r['entrepreneurs_individuels']} entrepreneurs individuels",
              f"- {r['adresse_exacte']} avec une adresse exacte, les autres à la commune",
              f"- {r['certifies']} avec une certification ou un label",
              f"- {r['avec_telephone_ou_site']} avec un téléphone ou un site (hors OpenStreetMap)",
              f"- {r['metiers_a_confirmer']} métiers à confirmer, non publiés"]
    lignes += [f"- exclus, {k} : {n}" for k, n in r["exclus"].items()]
    lignes += ["", "| Catégorie | Fiches | dont entrepreneurs individuels | Communes |", "|---|---|---|---|"]
    lignes += [f"| {c} | {x['fiches']} | {x['entrepreneurs_individuels']} | {x['communes']} |" for c, x in r["categories"].items()]
    lignes += ["", "| Source | Résultat |", "|---|---|"]
    lignes += [f"| {s} | {', '.join(f'{k} : {n}' for k, n in x.items())} |" for s, x in r["sources"].items()]
    lignes += ["", "Métiers : " + ", ".join(f"{m} {n}" for m, n in r["metiers"].items())]
    return "\n".join(lignes) + "\n"


def ecrire_csv(nom, lignes, colonnes):
    with open(DATA / nom, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, colonnes, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def main():
    cle = os.environ.get("INSEE_API_KEY", "").strip()
    if not cle:
        raise SystemExit("Variable INSEE_API_KEY absente (clé de l'API SIRENE).")
    retraits = frozenset(os.environ.get("RETRAITS", "").replace(",", " ").split())
    ref, gj = Referentiel(), communes_epci()
    communes = {f["properties"]["code"]: f["properties"]["nom"] for f in gj["features"]}
    api = Sirene(cle)
    bruts = (e for code in sorted(communes) for e in api.etablissements(code))
    gardes, refuses, exclus = trier(bruts, retraits)
    enrichissements, non_reconnus, bilan = sources.enrichir(gardes, refuses, ref, gj, dossier=DATA / "cache")
    fiches, a_verifier = construire(gardes, ref, communes, enrichissements)
    if len(fiches) < MINIMUM:
        raise SystemExit(f"Seulement {len(fiches)} fiches : collecte jugée incomplète, rien n'est écrit.")
    placer(fiches, gj)
    controler(fiches, ref, refuses)
    osm, bilan["OpenStreetMap"] = sources.completer_osm(fiches, gj, dossier=DATA / "cache")
    jour = datetime.date.today().isoformat()
    DATA.mkdir(exist_ok=True)
    r = rapport(fiches, a_verifier, exclus, ref, jour, bilan)
    (DATA / "professionnels.json").write_text(json.dumps({"date": jour, "fiches": fiches}, ensure_ascii=False), encoding="utf-8")
    (DATA / "communes.geojson").write_text(json.dumps(gj, ensure_ascii=False), encoding="utf-8")
    (DATA / "rapport.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "rapport.md").write_text(en_markdown(r), encoding="utf-8")
    (DATA / "osm.json").write_text(json.dumps({"licence": "ODbL, © les contributeurs d'OpenStreetMap", "date": jour, "fiches": osm},
                                              ensure_ascii=False), encoding="utf-8")
    ecrire_csv("a_verifier.csv", a_verifier, ["siret", "nom", "commune", "metier", "deja_dans_annuaire"])
    ecrire_csv("a_verifier_sources.csv", non_reconnus, ["source", "nom", "commune", "metiers", "motif"])
    log(en_markdown(r))


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        log(f"ARRÊT : {e}")
        sys.exit(1)
