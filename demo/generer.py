"""Fabrique un jeu de fiches FICTIVES, pour essayer et tester la page sans aucune donnée réelle.

    python demo/generer.py && python publication/exporter.py --data demo/data

Avec --en-ligne, met aussi à jour demo/donnees/, lu par la démonstration en ligne (site/?demo=1).
"""
import json
import random
import sys
from datetime import date
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent / "collecte"))
sys.path.insert(0, str(ICI.parent / "publication"))
import exporter  # noqa: E402
from localisation import dans_commune  # noqa: E402
from referentiel import Referentiel  # noqa: E402

NOMS = "Exemple Modèle Fictif Témoin Essai Démo Spécimen Maquette Échantillon Prototype".split()
BOURGS = {"Dives-sur-Mer": 9, "Cabourg": 9, "Houlgate": 5, "Dozulé": 5, "Merville-Franceville-Plage": 4, "Ranville": 3}


def au_hasard(alea, lat, lon, geometrie):
    """Point au hasard dans la commune (pas en mer, ni chez la voisine)."""
    for _ in range(50):
        p = round(lat + alea.gauss(0, .005), 6), round(lon + alea.gauss(0, .007), 6)
        if dans_commune(*p, geometrie):
            return p
    return lat, lon


def main():
    ref, alea = Referentiel(), random.Random(38)
    gj = json.loads((ICI / "communes.geojson").read_text(encoding="utf-8"))
    communes = [x["properties"] for x in gj["features"]]
    contours = {x["properties"]["code"]: x["geometry"] for x in gj["features"]}
    poids = [BOURGS.get(c["nom"], 1) for c in communes]
    fiches, osm = [], {}
    for i in range(600):
        m = list(ref.metiers)[i % len(ref.metiers)]
        x, c = ref.metiers[m], alea.choices(communes, poids)[0]
        if i < len(ref.metiers):              # chaque métier existe au moins à Dives-sur-Mer, citée dans les exemples
            c = next(x_ for x_ in communes if x_["nom"] == "Dives-sur-Mer")
        lon, lat = c["centre"]["coordinates"]
        ei = alea.random() < .5
        local = x["local_public"] == "oui" or not ei or (x["local_public"] == "enseigne" and alea.random() < .5)
        siret = f"{i:014d}"
        f = {"siret": siret, "nom": f"{x['libelle'].split(',')[0]} {alea.choice(NOMS)} {i + 1}", "metiers": {m: "SIRENE"},
             "commune": c["nom"], "code_commune": c["code"], "ei": ei, "position": "commune", "sources": {"identite": "SIRENE"},
             "lat": lat, "lon": lon}
        if local:
            y, x_ = au_hasard(alea, lat, lon, contours[c["code"]])
            f.update(position="adresse", adresse=f"{alea.randint(1, 90)} rue de l'Exemple", code_postal=c["codesPostaux"][0],
                     lat=y, lon=x_, precision="Numéro")
        if "energie" in x["categories"] or (m in ("isolation", "menuisier") and alea.random() < .3):
            f["certifications"] = [{"type": "RGE", "domaine": "Domaine de travaux fictif", "organisme": "Organisme fictif", "fin": "2027-12-31", "source": "ADEME, RGE"}]
            f["contacts"] = {"telephone": {"valeur": "02 00 00 00 00", "source": "ADEME, RGE"}}
        if "reparation" in x["categories"] and alea.random() < .4:
            f["certifications"] = [{"type": "QualiRépar", "paternite": "Source fictive", "source": "ADEME, économie circulaire"}]
        if m == "producteur" and alea.random() < .6:
            f["certifications"] = [{"type": "Agriculture biologique", "organisme": "Organisme fictif", "source": "Agence Bio"}]
        if local and alea.random() < .3:
            osm[siret] = {"telephone": "02 00 00 00 00", "horaires": "Mo-Fr 09:00-12:00,14:00-19:00; Sa 09:00-13:00; Su off",
                          "site": "https://example.org/", "osm": f"node/{i}"}
        fiches.append(f)
    sortie = ICI / "data"
    sortie.mkdir(exist_ok=True)
    jour = date.today().isoformat()
    for nom, x in (("professionnels.json", {"date": jour, "fiches": fiches}), ("communes.geojson", gj),
                   ("osm.json", {"licence": "ODbL, © les contributeurs d'OpenStreetMap", "date": jour, "fiches": osm})):
        (sortie / nom).write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    if "--en-ligne" in sys.argv:
        annuaire, lieux = exporter.preparer(sortie, ref)
        annuaire["demo"] = True
        (ICI / "donnees").mkdir(exist_ok=True)
        for nom, x in (("annuaire.json", annuaire), ("osm.json", lieux)):
            (ICI / "donnees" / nom).write_text(exporter.en_json(x), encoding="utf-8")


if __name__ == "__main__":
    main()
