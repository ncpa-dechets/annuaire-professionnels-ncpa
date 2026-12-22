# -*- coding: utf-8 -*-
"""python -m unittest discover tests      (aucun accès réseau, établissements fictifs)"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collecte"))
import collecte
import mesure_sources as ms
import pandas as pd
from fiches import creer_fiche, motif_exclusion
from referentiel import A_CONFIRMER, SUR, Referentiel

REF = Referentiel()
COMMUNES = {"14117": "Cabourg"}
CARRE = {"type": "Polygon", "coordinates": [[[-0.2, 49.2], [0, 49.2], [0, 49.4], [-0.2, 49.4], [-0.2, 49.2]]]}
GJ = {"features": [{"properties": {"code": "14117", "nom": "Cabourg", "codesPostaux": ["14390"],
                                   "centre": {"coordinates": [-0.1234567, 49.2834567]}}, "geometry": CARRE}]}


def etab(naf, cj="1000", enseigne=None, diff="O", diff_ul="O", nom="NAFRev2", passe=None, siret="11111111100011", etat="A"):
    periodes = [{"dateFin": None, "dateDebut": "2027-01-01", "etatAdministratifEtablissement": etat, "enseigne1Etablissement": enseigne,
                 "activitePrincipaleEtablissement": naf, "nomenclatureActivitePrincipaleEtablissement": nom}]
    if passe:
        periodes.append({"dateFin": "2026-12-31", "dateDebut": "2020-01-01", "etatAdministratifEtablissement": "A",
                         "activitePrincipaleEtablissement": passe, "nomenclatureActivitePrincipaleEtablissement": "NAFRev2"})
    return {"siret": siret, "siren": siret[:9], "statutDiffusionEtablissement": diff, "periodesEtablissement": periodes,
            "uniteLegale": {"categorieJuridiqueUniteLegale": cj, "statutDiffusionUniteLegale": diff_ul,
                            "denominationUniteLegale": None if cj == "1000" else "SOCIETE FICTIVE",
                            "prenomUsuelUniteLegale": "CAMILLE", "nomUniteLegale": "EXEMPLE"},
            "adresseEtablissement": {"numeroVoieEtablissement": "12", "typeVoieEtablissement": "RUE", "libelleVoieEtablissement": "DE LA MER",
                                     "codePostalEtablissement": "14390", "codeCommuneEtablissement": "14117"}}


def fiche(*a, **k):
    return creer_fiche(etab(*a, **k), REF, COMMUNES)[0]


class Protection(unittest.TestCase):
    def test_diffusion(self):
        self.assertEqual(motif_exclusion(etab("43.21A")), "")
        for diff, ul in (("P", "O"), ("O", "P"), (None, "O"), ("O", None), ("N", "N")):
            self.assertEqual(motif_exclusion(etab("43.21A", diff=diff, diff_ul=ul)), "diffusion partielle")

    def test_retrait_et_fermeture(self):
        self.assertEqual(motif_exclusion(etab("43.21A"), {"111111111"}), "retrait demandé")
        self.assertEqual(motif_exclusion(etab("43.21A", etat="F")), "fermé")

    def test_artisan_individuel_sans_adresse(self):
        f = fiche("43.21A", enseigne="CAMILLE ELEC")
        self.assertEqual(f["position"], "commune")
        self.assertNotIn("MER", json.dumps(f).upper())
        self.assertNotIn("_x", f)

    def test_commerce_individuel_avec_adresse(self):
        self.assertEqual(fiche("47.22Z")["adresse"], "12 Rue de la Mer")

    def test_coiffeur_selon_enseigne(self):
        self.assertEqual(fiche("96.02A")["position"], "commune")
        self.assertEqual(fiche("96.02A", enseigne="SALON FICTIF")["position"], "adresse")

    def test_societe_avec_adresse(self):
        self.assertEqual(fiche("43.21A", cj="5499")["position"], "adresse")

    def test_domicile_jamais_transmis_a_un_service(self):
        fiches, _, _ = collecte.construire([etab("43.21A"), etab("47.22Z", siret="22222222200022")], REF, COMMUNES)
        vus = []

        def faux(df, gj, dossier):
            vus.extend(df["siret"])
            return df.assign(lat=None, lon=None, precision="", localisation="Non localisé")
        with mock.patch.object(collecte, "localiser", faux), mock.patch.object(collecte, "DATA", Path("/tmp/essai-annuaire")):
            collecte.placer(fiches, GJ)
        self.assertEqual(vus, ["22222222200022"])
        for f in fiches:
            self.assertEqual((f["position"], f["lat"], f["lon"]), ("commune", 49.2835, -0.1235))


class Metiers(unittest.TestCase):
    def test_multi_categories(self):
        self.assertEqual(set(REF.metiers["terrassier"]["categories"]), {"jardin", "habitat"})

    def test_pas_de_prestation_deduite(self):
        f, a_confirmer = creer_fiche(etab("43.21A"), REF, COMMUNES)
        self.assertEqual(list(f["metiers"]), ["electricien"])
        self.assertEqual(a_confirmer, ["photovoltaique"])

    def test_metier_incertain_non_publie(self):
        f, a_confirmer = creer_fiche(etab("96.09Z"), REF, COMMUNES)
        self.assertIsNone(f)
        self.assertIn("toiletteur", a_confirmer)

    def test_naf2025(self):
        def m(code, passe=None):
            e = etab(code, nom="NAF25", passe=passe)
            return REF.metiers_naf(e["periodesEtablissement"][0], e["periodesEtablissement"])
        self.assertEqual(m("43.21G")["electricien"], SUR)
        self.assertEqual(m("47.81Y"), {"vente_auto": SUR})
        self.assertEqual(m("43.24Y")["serrurier"], A_CONFIRMER)               # plusieurs anciens codes possibles
        self.assertEqual(m("43.24Y", passe="43.32B"), {"serrurier": SUR})     # l'historique lève le doute
        self.assertEqual(m("99.99X"), {})

    def test_validation_du_service(self):
        with mock.patch.object(REF, "validations", [{"siret": "11111111100011", "metier": "toiletteur", "action": "ajouter"}]):
            f = fiche("96.09Z")
        self.assertEqual(f["metiers"], {"toiletteur": "Service NCPA"})

    def test_toutes_les_categories_ont_un_metier(self):
        self.assertEqual({c for m in REF.metiers.values() for c in m["categories"]}, set(REF.categories))


class Mesure(unittest.TestCase):
    def test_filtre_commune(self):
        ter = ms.Territoire(GJ)
        lignes = [{"Code postal": "14390", "Commune": "CABOURG", "SIRET": "11111111100011"},
                  {"Code postal": "14390", "Commune": "Varaville", "SIRET": "22222222200022"}]
        r = ms.mesurer_lignes(lignes, list(lignes[0]), ter, {"11111111100011"})
        self.assertEqual((r["lignes"], r["siret_distincts"], r["deja_dans_annuaire"]), (1, 1, 1))

    def test_colonnes_inconnues(self):
        self.assertIn("erreur", ms.mesurer_lignes([], ["a", "b"], ms.Territoire(GJ), set()))


if __name__ == "__main__":
    unittest.main()
