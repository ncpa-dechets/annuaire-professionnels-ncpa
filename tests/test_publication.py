import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "publication"), str(RACINE / "collecte")]
import collecte  # noqa: E402
import exporter  # noqa: E402
from referentiel import Referentiel  # noqa: E402

REF = Referentiel()


def fiche(**x):
    return {"siret": "1", "nom": "Exemple", "metiers": {"plombier": "SIRENE"}, "commune": "Cabourg", "code_commune": "14117",
            "ei": True, "position": "commune", "lat": 49.28, "lon": -.12, "sources": {"identite": "SIRENE"}, **x}


class Publication(unittest.TestCase):
    def test_seuls_les_champs_prevus_sortent(self):
        r = exporter.fiche_publique(fiche(note_interne="secret", courriel="a@example.org",
                                          contacts={"telephone": {"valeur": "02", "source": "x", "interne": 1}, "courriel": {"valeur": "a@example.org"}}), REF)
        self.assertEqual(set(r), {"siret", "nom", "commune", "code_commune", "position", "lat", "lon", "metiers", "contacts"})
        self.assertEqual(r["contacts"], {"telephone": {"valeur": "02", "source": "x"}})

    def test_adresse_d_un_artisan_a_domicile_arrete_la_publication(self):
        with self.assertRaises(ValueError):
            exporter.fiche_publique(fiche(position="adresse", adresse="1 rue de l'Exemple"), REF)

    def test_adresse_d_un_commerce_publiee(self):
        r = exporter.fiche_publique(fiche(metiers={"boulanger": "SIRENE"}, position="adresse", adresse="1 rue de l'Exemple", precision="Rue ou lieu-dit"), REF)
        self.assertEqual((r["adresse"], r["approx"]), ("1 rue de l'Exemple", True))

    def test_pas_de_mise_en_ligne_sans_contact(self):
        with self.assertRaises(SystemExit):
            exporter.verifier_reglages('  contact: "",\n  delegue: "x",')
        exporter.verifier_reglages('  contact: "a@example.org",\n  delegue: "x",')

    def test_centre_d_une_commune(self):
        carre = lambda x, c: [[[x, 0], [x + c, 0], [x + c, c], [x, c], [x, 0]]]
        self.assertEqual(collecte.centre({"type": "Polygon", "coordinates": carre(0, 2)})["coordinates"], [1, 1])
        self.assertEqual(collecte.centre({"type": "MultiPolygon", "coordinates": [carre(9, 1), carre(0, 4)]})["coordinates"], [2, 2])

    def test_limites_de_communes_partagees(self):
        """Deux communes voisines suivent exactement la même limite : ni chevauchement, ni vide entre elles."""
        gj = json.loads((RACINE / "demo" / "communes.geojson").read_text(encoding="utf-8"))
        vus = {}
        for f in gj["features"]:
            g = exporter.contour(f["geometry"])
            for tour in (t for p in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]) for t in p):
                for a, b in zip(tour, tour[1:]):
                    cle = tuple(sorted((tuple(a), tuple(b))))
                    vus[cle] = vus.get(cle, 0) + 1
        self.assertLessEqual(max(vus.values()), 2)
        self.assertGreater(sum(n == 2 for n in vus.values()) / len(vus), .5)      # le reste est le pourtour du territoire

    def test_osm_separe_et_limite_aux_fiches_publiees(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            gj = {"features": [{"properties": {"code": "14117", "nom": "Cabourg", "centre": {"coordinates": [-.12, 49.28]}},
                                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}]}
            for nom, x in (("professionnels.json", {"date": "2026-12-23", "fiches": [fiche()]}), ("communes.geojson", gj),
                           ("osm.json", {"licence": "ODbL", "date": "2026-12-23", "fiches": {"1": {"horaires": "24/7", "osm": "node/1"}, "2": {"site": "x"}}})):
                (d / nom).write_text(json.dumps(x), encoding="utf-8")
            annuaire, osm = exporter.preparer(d, REF)
        self.assertEqual(set(osm["fiches"]), {"1"})
        self.assertNotIn("horaires", json.dumps(annuaire["fiches"]))


if __name__ == "__main__":
    unittest.main()
