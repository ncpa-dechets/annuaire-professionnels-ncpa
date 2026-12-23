import datetime
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "controle"), str(RACINE / "collecte")]
import controler  # noqa: E402
from referentiel import Referentiel  # noqa: E402

JOUR = datetime.date(2026, 12, 23)


def fiche(n, **x):
    return {"siret": f"{n:09d}00011", "nom": f"Exemple {n}", "metiers": {"plombier": "SIRENE"}, "commune": "Cabourg", "code_commune": "14117", **x}


def annonce(n, famille, nature="", date="2026-10-01", **x):
    return {"registre": [f"{n:09d}", "000 000"], "familleavis": famille, "jugement": '{"nature": "%s"}' % nature, "dateparution": date, **x}


def constats(fiches, osm=None, annonces=(), visiter=lambda u: ("ok", "")):
    lignes, resume = controler.controler(fiches, osm or {}, Referentiel(), JOUR, annonces, visiter)
    return {(l["siret"][:9].lstrip("0"), l["constat"].split(",")[0]) for l in lignes if l["priorite"] != controler.SONDAGE}, lignes, resume


class Controle(unittest.TestCase):
    def test_annonces_legales(self):
        f = controler.cessations([annonce(1, "radiation"), annonce(2, "collective", "Jugement d'ouverture de liquidation judiciaire"),
                                  annonce(3, "collective", "Jugement d'ouverture d'une procédure de redressement judiciaire"),
                                  annonce(4, "radiation", typeavis="annulation"),
                                  annonce(5, "collective", "Jugement prononçant la liquidation judiciaire", "2025-01-01"),
                                  annonce(5, "collective", "Jugement arrêtant le plan de redressement", "2025-06-01")])
        self.assertEqual({s.lstrip("0"): x[0] for s, x in f.items()}, {"1": "Radiation du registre du commerce", "2": "Liquidation judiciaire"})

    def test_sites_et_telephones(self):
        c = lambda tel, site="": {"contacts": {"telephone": {"valeur": tel}, **({"site": {"valeur": site}} if site else {})}}
        fiches = [fiche(1, **c("02 00 00 00 01", "https://a.example")), fiche(2, **c("02 00 00 00 02", "https://b.example")),
                  fiche(3, **c("02 00 00 00 03", "https://c.example")), fiche(4, **c("02 00 00 00 09")), fiche(5, **c("02 00 00 00 09")), fiche(6, **c("02 00 00 00 06"))]
        pages = {"https://a.example": ("absent", ""), "https://b.example": ("ok", "<p>Autre chose</p>"), "https://c.example": ("ok", "Tél. 02.00.00.00.03")}
        r, _, resume = constats(fiches, {fiche(6)["siret"]: {"telephone": "02 00 00 00 07"}}, visiter=pages.get)
        self.assertEqual(r, {("1", "Le site internet n'existe plus"), ("2", "Le site ne cite ni le nom"), ("4", "Numéro partagé avec une autre entreprise"),
                             ("5", "Numéro partagé avec une autre entreprise"), ("6", "Deux numéros de téléphone selon les sources")})

    def test_doublon_et_fin_de_certification(self):
        r, _, _ = constats([fiche(1, nom="Même nom"), fiche(2, nom="MEME NOM"), fiche(3, certifications=[{"type": "RGE", "fin": "2027-01-10"}])])
        self.assertEqual({x[1] for x in r}, {"Même nom dans la même commune", "Certification valable jusqu'au 10/01/2027"})

    def test_echantillon_sans_les_fiches_deja_signalees(self):
        _, lignes, _ = constats([fiche(n) for n in range(1, 60)], annonces=[annonce(1, "radiation")])
        tirees = [l["siret"] for l in lignes if l["priorite"] == controler.SONDAGE]
        self.assertEqual(len(tirees), controler.ECHANTILLON)
        self.assertNotIn(fiche(1)["siret"], tirees)

    def test_rapport_chiffre(self):
        coffre = controler.chiffrer("Exemple secret", "un mot de passe long")
        self.assertNotIn("Exemple", str(coffre))
        self.assertTrue(controler.en_csv([{"nom": "=1+1"}]).splitlines()[1].startswith(";'=1+1"))


if __name__ == "__main__":
    unittest.main()
