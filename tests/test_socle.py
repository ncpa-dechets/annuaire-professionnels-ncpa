# -*- coding: utf-8 -*-
"""python -m unittest discover tests      (aucun accès réseau, établissements fictifs)"""
import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collecte"))
import collecte
import sources
from fiches import creer_fiche, metiers_sirene, motif_exclusion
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
    e = etab(*a, **k)
    return creer_fiche(e, metiers_sirene(e, REF), REF, COMMUNES)


def a_confirmer(naf):
    return [m for m, x in metiers_sirene(etab(naf), REF).items() if x["confiance"] != "sur"]


def construire(*etabs, plus=None):
    gardes, refuses, _ = collecte.trier(etabs)
    return collecte.construire(gardes, REF, COMMUNES, plus)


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
        fiches, _ = construire(etab("43.21A"), etab("47.22Z", siret="22222222200022"))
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
        self.assertEqual(list(fiche("43.21A")["metiers"]), ["electricien"])
        self.assertEqual(a_confirmer("43.21A"), ["photovoltaique"])

    def test_metier_incertain_non_publie(self):
        self.assertIsNone(fiche("96.09Z"))
        self.assertIn("toiletteur", a_confirmer("96.09Z"))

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


JOUR = datetime.date(2026, 12, 22)
RGE = {"siret": "11111111100011", "nom_entreprise": "SOCIETE FICTIVE", "adresse": "12 rue de la Mer", "commune": "CABOURG", "email": "x@exemple.fr",
       "domaine": "Panneaux solaires photovoltaïques", "organisme": "qualitenr", "nom_qualification": "QualiPV",
       "lien_date_fin": "2027-06-30", "telephone": "+33 2 31 00 00 00", "site_internet": "www.exemple.fr"}


def index(*etabs):
    gardes, refuses, _ = collecte.trier(etabs)
    return sources.Index(gardes, refuses, COMMUNES)


class Sources(unittest.TestCase):
    def rge(self, idx, **k):
        x = sources.interpreter_rge({**RGE, **k}, REF, JOUR)
        return sources.rapprocher([x] if x else [], idx)

    def test_certification_confirme_un_metier(self):
        e = etab("43.21A", cj="5499")
        plus, _, _ = self.rge(index(e))
        f = construire(e, plus=plus)[0][0]
        self.assertEqual(f["metiers"], {"electricien": "SIRENE", "photovoltaique": "ADEME, RGE"})
        self.assertEqual(f["contacts"]["telephone"]["valeur"], "02 31 00 00 00")
        self.assertEqual(f["certifications"][0]["fin"], "2027-06-30")
        self.assertNotIn("x@exemple.fr", json.dumps(f))

    def test_qualification_expiree(self):
        for fin in ("2026-12-21", "", None):
            self.assertEqual(self.rge(index(etab("43.21A", cj="5499")), lien_date_fin=fin)[0], {})

    def test_diffusion_partielle_ne_revient_pas(self):
        plus, a_verifier, bilan = self.rge(index(etab("43.21A", diff="P")))
        self.assertEqual((plus, a_verifier), ({}, []))

    def test_rapprochement_par_nom_et_adresse(self):
        e = etab("43.21A", cj="5499")
        self.assertEqual(list(self.rge(index(e), siret="", adresse="12 RUE DE LA MER")[0]), ["11111111100011"])
        plus, a_verifier, _ = self.rge(index(e), siret="", adresse="3 avenue Fictive")
        self.assertEqual((plus, len(a_verifier)), ({}, 1))                       # même nom, autre rue : à vérifier
        jumeau = etab("43.21A", cj="5499", siret="33333333300033")
        self.assertEqual(self.rge(index(e, jumeau), siret="")[0], {})            # deux candidats : jamais fusionné

    def test_economie_circulaire(self):
        base = {"siret": "", "nom": "X", "type_dacteur": "artisan", "reparer": "velo|jouet", "qualites_et_labels": "reparacteur"}
        x = sources.interpreter_circulaire(base, REF)
        self.assertEqual(x["metiers"], {"velo"})
        self.assertEqual(x["certifications"][0]["type"], "Répar'Acteurs")
        self.assertIsNone(sources.interpreter_circulaire({**base, "type_dacteur": "pav_public"}, REF))
        self.assertIsNone(sources.interpreter_circulaire({**base, "reparer": "", "type_de_services": "structure_de_collecte"}, REF))

    def test_adresse_protegee_malgre_une_source(self):
        e = etab("95.29Z", enseigne="CYCLES FICTIFS")
        f = construire(e, plus={"11111111100011": {"metiers": {"velo": "ADEME, économie circulaire", "electricien": "ADEME, RGE"}}})[0][0]
        self.assertEqual(f["position"], "commune")

    def test_nettoyage(self):
        self.assertEqual(sources.telephone("0033231000000"), "02 31 00 00 00")
        self.assertEqual(sources.telephone("12"), "")
        self.assertEqual(sources.site("exemple.fr"), "https://exemple.fr")
        for mauvais in ("javascript:alert(1)", "http://a b.fr", "contact@exemple.fr", ""):
            self.assertEqual(sources.site(mauvais), "")

    def test_osm(self):
        f = [{"siret": "1", "nom": "Boucherie Fictive", "position": "adresse", "lat": 49.28, "lon": -0.12},
             {"siret": "2", "nom": "Camille Exemple", "position": "commune", "lat": 49.28, "lon": -0.12}]
        el = [{"type": "node", "id": 1, "lat": 49.2801, "lon": -0.12, "tags": {"name": "Boucherie Fictive", "opening_hours": "Tu-Sa 08:00-19:00"}},
              {"type": "node", "id": 2, "lat": 49.28, "lon": -0.12, "tags": {"name": "Camille Exemple", "phone": "0231000000"}}]
        with mock.patch.object(sources, "interroger_osm", lambda q: el):
            res, bilan = sources.completer_osm(f, GJ)
        self.assertEqual(res, {"1": {"horaires": "Tu-Sa 08:00-19:00", "osm": "node/1"}})

    def test_controle_final(self):
        f = construire(etab("43.21A"))[0]
        collecte.controler([{k: x for k, x in f[0].items()}], REF, set())
        with self.assertRaises(SystemExit):
            collecte.controler([{**f[0], "adresse": "12 Rue de la Mer"}], REF, set())
        with self.assertRaises(SystemExit):
            collecte.controler(f, REF, {"11111111100011"})


class Reserve(unittest.TestCase):
    def test_reprise_de_la_derniere_lecture(self):
        def panne():
            raise RuntimeError("panne")
        jour = datetime.date(2026, 12, 23)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with self.assertRaises(RuntimeError):
                sources.lire_ou_reprendre("X", panne, d, jour)
            sources.lire_ou_reprendre("X", lambda: [{"a": 1, "email": "x@example.org", "tags": {"contact:email": "y"}}], d, jour)
            self.assertEqual(sources.lire_ou_reprendre("X", panne, d, jour + datetime.timedelta(3)),
                             ([{"a": 1, "tags": {}}], "2026-12-23"))
            with self.assertRaises(RuntimeError):         # trop ancien
                sources.lire_ou_reprendre("X", panne, d, jour + datetime.timedelta(16))


if __name__ == "__main__":
    unittest.main()
