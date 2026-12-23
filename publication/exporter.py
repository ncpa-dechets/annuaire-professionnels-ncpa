"""Prépare la page à publier : copie le site et n'y place que des informations publiables.

    python publication/exporter.py                 → dossier public/ (à héberger)
    python publication/exporter.py --fichier-unique → public/ et essai.html, une page à ouvrir d'un double-clic

Seuls les champs listés ici sortent. Un champ ajouté plus tard aux fiches reste donc interne tant qu'il n'est pas écrit ci-dessous.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "collecte"))
from referentiel import Referentiel  # noqa: E402

CHAMPS = ("siret", "nom", "commune", "code_commune", "position", "lat", "lon")
CHAMPS_ADRESSE = ("adresse", "code_postal", "complement_adresse")
CHAMPS_CERTIFICATION = ("type", "domaine", "organisme", "qualification", "fin", "activites", "paternite", "source")
CHAMPS_OSM = ("telephone", "site", "horaires", "osm")


def garder(x, champs):
    return {c: x[c] for c in champs if x.get(c) not in (None, "", [], {})}


def fiche_publique(f, ref):
    """Fiche réduite aux champs publiables. Dernière vérification : pas d'adresse pour un métier exercé chez le client."""
    if f.get("ei") and any(f.get(c) for c in CHAMPS_ADRESSE) and all(ref.metiers[m]["local_public"] == "non" for m in f["metiers"]):
        raise ValueError(f"Adresse d'un entrepreneur individuel exerçant chez le client ({f['siret']}) : publication arrêtée.")
    r = garder(f, CHAMPS)
    r.update(garder(f, CHAMPS_ADRESSE))
    if f["position"] == "adresse" and f.get("precision") == "Rue ou lieu-dit":
        r["approx"] = True
    r["metiers"] = f["metiers"]
    if f.get("certifications"):
        r["certifications"] = [garder(c, CHAMPS_CERTIFICATION) for c in f["certifications"]]
    if f.get("contacts"):
        r["contacts"] = {k: garder(c, ("valeur", "source", "paternite")) for k, c in f["contacts"].items() if k in ("telephone", "site")}
    return r


def contour(geometrie):
    """Contour au mètre près. Tous les points sont gardés : en retirer commune par commune décalerait les limites partagées."""
    def points(x):
        if isinstance(x[0], (int, float)):
            return [round(x[0], 5), round(x[1], 5)]
        y = [points(z) for z in x]
        return [z for i, z in enumerate(y) if i == 0 or z != y[i - 1]] if isinstance(x[0][0], (int, float)) else y
    return {"type": geometrie["type"], "coordinates": points(geometrie["coordinates"])}


def preparer(data, ref):
    lire = lambda nom: json.loads((data / nom).read_text(encoding="utf-8"))
    pro, osm, gj = lire("professionnels.json"), lire("osm.json"), lire("communes.geojson")
    fiches = [fiche_publique(f, ref) for f in pro["fiches"]]
    sirets = {f["siret"] for f in fiches}
    communes = []
    for x in gj["features"]:
        p = x["properties"]
        lon, lat = p["centre"]["coordinates"]
        communes.append({"code": p["code"], "nom": p["nom"], "codes_postaux": p.get("codesPostaux", []), "lat": lat, "lon": lon,
                         "contour": contour(x["geometry"])})
    annuaire = {
        "date": pro["date"],
        "categories": [{"id": c, "libelle": x["libelle"]} for c, x in sorted(ref.categories.items(), key=lambda y: int(y[1]["ordre"]))],
        "metiers": [{"id": m, "libelle": x["libelle"], "categories": x["categories"], "synonymes": x["synonymes"]}
                    for m, x in ref.metiers.items()],
        "communes": sorted(communes, key=lambda c: c["nom"]),
        "fiches": fiches,
    }
    # OpenStreetMap reste dans son propre fichier : sa licence (ODbL) ne s'étend pas au reste de l'annuaire.
    lieux = {"licence": osm.get("licence", ""), "date": osm.get("date", ""),
             "fiches": {s: garder(x, CHAMPS_OSM) for s, x in osm.get("fiches", {}).items() if s in sirets}}
    return annuaire, lieux


def en_json(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def fichier_unique(site, annuaire, lieux):
    """La même page en un seul fichier : un navigateur refuse de lire des données voisines sur une page ouverte depuis le disque."""
    page = (site / "index.html").read_text(encoding="utf-8")
    sans_fin = lambda t: t.replace("</script", "<\\/script").replace("<!--", "<\\!--")
    page = re.sub(r'<link rel="stylesheet" href="([^"]+)">',
                  lambda m: "<style>" + (site / m[1]).read_text(encoding="utf-8") + "</style>", page)
    donnees = f"<script>window.DONNEES={{annuaire:{sans_fin(en_json(annuaire))},osm:{sans_fin(en_json(lieux))}}}</script>"
    page = re.sub(r'<script src="([^"]+)"></script>',
                  lambda m: "<script>" + sans_fin((site / m[1]).read_text(encoding="utf-8")) + "</script>", page)
    return page.replace("<!-- donnees -->", donnees)


def verifier_reglages(config):
    """Les personnes citées doivent pouvoir demander une correction ou un retrait : sans contact, pas de mise en ligne."""
    vides = [c for c in ("contact", "delegue") if not re.search(rf'^\s*{c}: "[^"]+"', config, re.M)]
    if vides:
        raise SystemExit("Mise en ligne arrêtée : compléter " + " et ".join(vides) + " dans site/js/config.js.")


def main():
    a = argparse.ArgumentParser(description="Prépare la page à publier")
    a.add_argument("--data", type=Path, default=RACINE / "data")
    a.add_argument("--sortie", type=Path, default=RACINE / "public")
    a.add_argument("--fichier-unique", action="store_true")
    a.add_argument("--en-ligne", action="store_true", help="refuse une page sans contact ni délégué à la protection des données")
    o = a.parse_args()
    if o.en_ligne:
        verifier_reglages((RACINE / "site" / "js" / "config.js").read_text(encoding="utf-8"))
    ref = Referentiel()
    annuaire, lieux = preparer(o.data, ref)
    if o.sortie.exists():
        shutil.rmtree(o.sortie)
    shutil.copytree(RACINE / "site", o.sortie)
    (o.sortie / "donnees").mkdir()
    (o.sortie / "donnees" / "annuaire.json").write_text(en_json(annuaire), encoding="utf-8")
    (o.sortie / "donnees" / "osm.json").write_text(en_json(lieux), encoding="utf-8")
    if o.fichier_unique:
        (o.sortie.parent / "essai.html").write_text(fichier_unique(RACINE / "site", annuaire, lieux), encoding="utf-8")
    print(f"{len(annuaire['fiches'])} fiches prêtes dans {o.sortie}")


if __name__ == "__main__":
    main()
