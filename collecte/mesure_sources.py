# -*- coding: utf-8 -*-
"""
Mesure de la couverture des autres sources sur les 38 communes : comptages seulement, rien n'est conservé.
    python collecte/mesure_sources.py      (après collecte.py, pour compter aussi les SIRET communs)

Les noms de colonnes sont recherchés dans chaque fichier : le rapport indique ceux qui ont été reconnus.
Une source en panne ou inattendue est signalée sans bloquer les autres.
"""
import collections
import csv
import io
import json
import re
import time
import unicodedata

import requests

from collecte import DATA, communes_epci
from localisation import dans_commune, emprise

RGE = "https://data.ademe.fr/data-fair/api/v1/datasets/liste-des-entreprises-rge-2/lines"
FICHIERS = {
    "ADEME, économie circulaire": "https://www.data.gouv.fr/api/1/datasets/r/0e864a1c-b147-4549-a2dd-0b918e70c53c",
    "Agence Bio": "https://www.data.gouv.fr/api/1/datasets/r/657789db-d349-4554-aef6-eabde4bd1c57",
}
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]      # serveurs publics, essayés tour à tour
# Colonnes décrivant des activités, jamais des personnes : leurs valeurs sont comptées dans le rapport
VOCABULAIRE = {"domaine", "meta domaine", "nom qualification", "particulier", "type dacteur", "type de services",
               "propositions de services", "qualites et labels", "public accueilli", "reparer", "acheter", "louer",
               "lieu prestation", "paternite", "activites"}
AGENT = {"User-Agent": "annuaire-professionnels (mesure de couverture)"}


def norm(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


def colonne(champs, *motifs):
    """Premier champ dont le nom contient tous les mots d'un des motifs, dans l'ordre des motifs."""
    for motif in motifs:
        for c in champs:
            if set(norm(motif).split()) <= set(norm(c).split()):
                return c
    return None


class Territoire:
    def __init__(self, gj):
        self.gj = gj
        self.codes = {f["properties"]["code"] for f in gj["features"]}
        self.noms = {(cp, norm(f["properties"]["nom"])) for f in gj["features"] for cp in f["properties"]["codesPostaux"]}
        self.cps = sorted({cp for cp, _ in self.noms})

    def filtre(self, champs):
        """Fonction « cette ligne est-elle sur le territoire ? », ou None si les colonnes manquent."""
        siege = colonne(champs, "code postal siege social")
        if siege and not colonne(champs, "commune", "ville"):   # Agence Bio : seul le code postal du siège est donné
            return lambda r: str(r.get(siege) or "").strip().zfill(5) in self.cps, [siege]
        insee = colonne(champs, "code insee", "code commune", "insee")
        if insee:
            return lambda r: str(r.get(insee) or "").strip() in self.codes, [insee]
        cp, com = colonne(champs, "code postal", "cp"), colonne(champs, "commune", "ville")
        if cp and com:
            def f(r):
                nom = norm(r.get(com)).replace("st ", "saint ")
                return (str(r.get(cp) or "").strip().split(".")[0].zfill(5), nom) in self.noms
            return f, [cp, com]
        return None, []


def mesurer_lignes(lignes, champs, ter, connus):
    dedans, reconnues = ter.filtre(champs)
    if not dedans:
        return {"erreur": "colonnes de commune non reconnues", "colonnes": list(champs)[:60]}
    c_siret = colonne(champs, "siret")
    n, sirets, vocabulaire = 0, set(), {c: collections.Counter() for c in champs if norm(c) in VOCABULAIRE}
    for r in lignes:
        if dedans(r):
            n += 1
            for c, compte in vocabulaire.items():
                compte[str(r.get(c) or "")[:300]] += 1
            s = re.sub(r"\D", "", str(r.get(c_siret) or "")) if c_siret else ""
            if len(s) == 14:
                sirets.add(s)
    return {"lignes": n, "siret_distincts": len(sirets), "deja_dans_annuaire": len(sirets & connus),
            "colonnes_utilisees": reconnues + ([c_siret] if c_siret else []), "colonnes": list(champs)[:60],
            "vocabulaire": {c: dict(x.most_common(60)) for c, x in vocabulaire.items()}}


def mesurer_fichier(url, ter, connus):
    with requests.get(url, headers=AGENT, timeout=300, stream=True) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        texte = io.TextIOWrapper(r.raw, encoding="utf-8-sig", errors="replace", newline="")
        entete = texte.readline()
        sep = max(",;\t", key=entete.count)
        champs = next(csv.reader([entete], delimiter=sep))
        return mesurer_lignes(csv.DictReader(texte, fieldnames=champs, delimiter=sep), champs, ter, connus)


def mesurer_rge(ter, connus):
    lignes = []
    for cp in ter.cps:
        url, params = RGE, {"q": cp, "size": 1000}
        while url:
            r = requests.get(url, params=params, headers=AGENT, timeout=60)
            r.raise_for_status()
            d = r.json()
            lignes += d.get("results") or []
            url, params = d.get("next"), None
    uniques = list({json.dumps(x, sort_keys=True): x for x in lignes}.values())
    champs = list(dict.fromkeys(k for x in uniques for k in x))
    return mesurer_lignes(uniques, champs, ter, connus)


def interroger_osm(q, essais=2):
    """Les serveurs publics d'OpenStreetMap sont souvent saturés : plusieurs serveurs, plusieurs essais."""
    erreur = None
    for k in range(essais):
        for url in OVERPASS:
            try:
                r = requests.post(url, data={"data": q}, headers=AGENT, timeout=180)
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                erreur = e
        time.sleep(30 * (k + 1))
    raise erreur


def mesurer_osm(ter):
    o, s, e, n = emprise(ter.gj, marge=0)
    zone = f"({s},{o},{n},{e})"
    q = f'[out:json][timeout:120];(nwr["shop"]{zone};nwr["craft"]{zone};nwr["amenity"~"^(fuel|driving_school|car_rental|car_wash|pharmacy)$"]{zone};);out center tags;'
    r = interroger_osm(q)
    c = collections.Counter()
    for x in r.json()["elements"]:
        p = x.get("center") or x
        if not any(dans_commune(p["lat"], p["lon"], f["geometry"]) for f in ter.gj["features"]):
            continue
        t = x.get("tags") or {}
        c["lignes"] += 1
        for cle in ("shop", "craft", "amenity"):
            if t.get(cle):
                c[f"{cle}={t[cle]}"] += 1
        c["telephone"] += bool(t.get("phone") or t.get("contact:phone"))
        c["site"] += bool(t.get("website") or t.get("contact:website"))
        c["horaires"] += bool(t.get("opening_hours"))
        c["siret"] += bool(t.get("ref:FR:SIRET"))
    return dict(c)


def main():
    ter = Territoire(communes_epci())
    f = DATA / "professionnels.json"
    connus = {x["siret"] for x in json.loads(f.read_text(encoding="utf-8"))["fiches"]} if f.exists() else set()
    mesures = {"ADEME, RGE": lambda: mesurer_rge(ter, connus), "OpenStreetMap": lambda: mesurer_osm(ter),
               **{nom: (lambda u=url: mesurer_fichier(u, ter, connus)) for nom, url in FICHIERS.items()}}
    res = {}
    for nom, action in mesures.items():
        try:
            res[nom] = action()
        except Exception as e:
            res[nom] = {"erreur": f"{type(e).__name__} : {str(e)[:200]}"}
    DATA.mkdir(exist_ok=True)
    (DATA / "sources.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("# Couverture des autres sources\n")
    for nom, x in res.items():
        print(f"- **{nom}** : " + ", ".join(f"{k} = {y}" for k, y in x.items()))


if __name__ == "__main__":
    main()
