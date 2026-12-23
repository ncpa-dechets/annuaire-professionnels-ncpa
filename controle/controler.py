"""Contrôle des vraies fiches : repère ce qui paraît faux ou dépassé et prépare une liste à vérifier par une personne.

    python controle/controler.py              (après collecte/collecte.py, qui remplit data/)

Rien n'est corrigé automatiquement. Le rapport complet n'est écrit que chiffré (data/controle.html, à ouvrir avec le mot de passe
CONTROLE_MOT_DE_PASSE) ; seuls des comptages sont affichés, car le journal d'un dépôt public est lisible par tous.
"""
import base64
import collections
import csv
import datetime
import hashlib
import io
import json
import os
import re
import secrets
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "collecte"))
from referentiel import Referentiel  # noqa: E402

DATA = RACINE / "data"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; annuaire-professionnels, verification des liens)"}
BODACC = "https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/exports/json"
DEPARTEMENT, RECUL_BODACC = "14", 730      # jours d'annonces relus
francais = lambda d: "/".join(reversed(d[:10].split("-")))
ECHANTILLON = 30                           # fiches tirées au sort chaque mois, à vérifier par téléphone
ALERTE_FIN = 45                            # jours avant la fin d'une certification
MOT_DE_PASSE_MIN = 12
HAUTE, MOYENNE, INFO, SONDAGE = "1. À vérifier en premier", "2. À vérifier", "3. Pour information", "4. Échantillon du mois"
COLONNES = ["priorite", "nom", "commune", "metiers", "constat", "action", "telephone", "site", "siret"]


def cle(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


# --------------------------------------------------------------------------- annonces légales
def _objet(x):
    try:
        return x if isinstance(x, (dict, list)) else json.loads(x or "{}")
    except ValueError:
        return {}


def lire_bodacc(jour):
    depuis = (jour - datetime.timedelta(RECUL_BODACC)).isoformat()
    r = requests.get(BODACC, timeout=180, params={"where": f'numerodepartement="{DEPARTEMENT}" and dateparution >= date\'{depuis}\' '
                                                            'and familleavis in ("radiation","collective")'})
    r.raise_for_status()
    return r.json()


def cessations(annonces):
    """{SIREN: (motif, date)} : radiation, ou dernière décision de justice allant vers la fermeture."""
    dernieres = {}
    for a in sorted(annonces, key=lambda a: str(a.get("dateparution") or "")):
        if "annulation" in cle(a.get("typeavis")):
            continue
        registre = a.get("registre") or []
        sirens = {s for s in (re.sub(r"\D", "", str(x)) for x in (registre if isinstance(registre, list) else str(registre).split(","))) if len(s) == 9}
        jugement = _objet(a.get("jugement"))
        nature = cle(jugement.get("nature") if isinstance(jugement, dict) else "")
        if a.get("familleavis") == "radiation":
            motif = "Radiation du registre du commerce"
        elif "creance" in nature or "etat des" in nature:
            continue                        # étape de procédure, ne dit rien de l'issue
        elif "cloture" in nature:
            motif = "Procédure judiciaire clôturée"
        elif "liquidation" in nature:
            motif = "Liquidation judiciaire"
        else:
            motif = None                    # sauvegarde, redressement, plan : l'activité continue
        for s in sirens:
            dernieres[s] = (motif, str(a.get("dateparution"))[:10])
    return {s: x for s, x in dernieres.items() if x[0]}


# --------------------------------------------------------------------------- sites internet
def visiter(url):
    """(état, texte) ; état : ok, absent (page ou domaine disparu) ou inconnu (refus de robot, lenteur…)."""
    etat = "inconnu"
    for _ in range(2):
        try:
            with requests.get(url, headers=AGENT, timeout=20, stream=True) as r:
                if r.status_code in (404, 410):
                    return "absent", ""
                if r.status_code >= 400:
                    continue
                contenu = b"".join(b for _, b in zip(range(60), r.iter_content(16384)))
                return "ok", contenu.decode(r.encoding or "utf-8", "replace")
        except requests.exceptions.SSLError:
            return "inconnu", ""
        except requests.exceptions.ConnectionError as e:
            etat = "absent" if re.search(r"NameResolution|Name or service not known|getaddrinfo", str(e)) else "inconnu"
        except (requests.RequestException, LookupError):
            pass
    return etat, ""


def site_concorde(f, tel, texte):
    """Le site cite-t-il le SIREN, le téléphone ou le nom du professionnel ?"""
    chiffres = re.sub(r"[\s.\-]|&nbsp;", "", texte)
    if f["siret"][:9] in chiffres or (tel and re.sub(r"\D", "", tel) in chiffres):
        return True
    mots = [m for m in cle(f["nom"]).split() if len(m) > 3]
    page = " " + cle(re.sub(r"<[^>]+>", " ", texte)) + " "
    return bool(mots) and all(m in page for m in mots)


# --------------------------------------------------------------------------- contrôle
def controler(fiches, osm, ref, jour, annonces, visiter=visiter):
    """(lignes du rapport, comptages)."""
    fermes = cessations(annonces)
    contacts = {}
    for f in fiches:
        c, o = f.get("contacts") or {}, osm.get(f["siret"], {})
        tels = [t for t in ((c.get("telephone") or {}).get("valeur"), o.get("telephone")) if t]
        contacts[f["siret"]] = (tels, (c.get("site") or {}).get("valeur") or o.get("site") or "")
    par_tel = collections.defaultdict(set)
    for f in fiches:
        for t in contacts[f["siret"]][0]:
            par_tel[t].add(f["siret"][:9])
    par_nom = collections.Counter((cle(f["nom"]), f["code_commune"]) for f in fiches)
    avec_site = [f for f in fiches if contacts[f["siret"]][1].startswith(("http://", "https://"))]
    with ThreadPoolExecutor(8) as ex:
        visites = dict(zip((f["siret"] for f in avec_site), ex.map(lambda f: visiter(contacts[f["siret"]][1]), avec_site)))

    lignes, bilan, signalees = [], collections.Counter(), set()

    def ajouter(f, priorite, constat, action, categorie):
        tels, web = contacts[f["siret"]]
        lignes.append({"priorite": priorite, "nom": f["nom"], "commune": f["commune"], "siret": f["siret"], "constat": constat, "action": action,
                       "metiers": ", ".join(ref.metiers[m]["libelle"] for m in f["metiers"]), "telephone": " / ".join(dict.fromkeys(tels)), "site": web})
        bilan[categorie] += 1
        if priorite != INFO:
            signalees.add(f["siret"])

    recoupees = 0
    for f in fiches:
        siret, (tels, web) = f["siret"], contacts[f["siret"]]
        concorde = False
        if siret[:9] in fermes:
            motif, date = fermes[siret[:9]]
            ajouter(f, HAUTE, f"{motif}, annonce légale du {francais(date)}", "Vérifier si l'activité continue. Sinon, retirer la fiche.", "annonces légales de cessation")
        etat, texte = visites.get(siret, ("", ""))
        if etat == "absent":
            ajouter(f, HAUTE, "Le site internet n'existe plus", "Chercher le nouveau site. Le corriger à la source (ADEME ou OpenStreetMap).", "sites internet disparus")
        elif etat == "ok":
            concorde = site_concorde(f, tels[0] if tels else "", texte)
            if not concorde:
                ajouter(f, MOYENNE, "Le site ne cite ni le nom, ni le téléphone, ni le SIREN sur sa page d'accueil", "Ouvrir le site et vérifier que c'est le bon.", "sites internet à relire")
        if len(set(tels)) > 1:
            ajouter(f, MOYENNE, "Deux numéros de téléphone selon les sources", "Appeler pour savoir lequel est bon.", "téléphones contradictoires")
        if any(len(par_tel[t]) > 1 for t in tels):
            ajouter(f, MOYENNE, "Numéro partagé avec une autre entreprise", "Vérifier à qui appartient le numéro.", "téléphones partagés")
        if par_nom[(cle(f["nom"]), f["code_commune"])] > 1:
            ajouter(f, MOYENNE, "Même nom dans la même commune", "Vérifier qu'il ne s'agit pas d'un doublon.", "doublons possibles")
        fins = [c["fin"][:10] for c in f.get("certifications") or [] if c.get("fin")]
        if fins and (datetime.date.fromisoformat(max(fins)) - jour).days <= ALERTE_FIN:
            ajouter(f, INFO, f"Certification valable jusqu'au {francais(max(fins))}", "Rien à faire : elle disparaîtra d'elle-même si elle n'est pas renouvelée.", "certifications bientôt terminées")
        recoupees += bool(concorde or f.get("certifications") or f.get("contacts") or siret in osm)

    # Échantillon tiré au sort, différent chaque mois : il mesure la fiabilité des fiches qui ne déclenchent aucune alerte
    tirage = lambda f: hashlib.sha256(f"{jour:%Y-%m}{f['siret']}".encode()).hexdigest()
    for f in sorted((f for f in fiches if f["siret"] not in signalees), key=tirage)[:ECHANTILLON]:
        ajouter(f, SONDAGE, "Tirée au sort", "Vérifier que le professionnel exerce encore, son métier et sa commune.", "fiches tirées au sort")
    lignes.sort(key=lambda x: (x["priorite"], x["constat"].split(",")[0], x["commune"], x["nom"]))
    resume = {"fiches": len(fiches), "recoupées par une deuxième source": recoupees, "sites internet visités": len(visites),
              "sites internet non vérifiables": sum(e == "inconnu" for e, _ in visites.values()), **bilan}
    return lignes, resume


# --------------------------------------------------------------------------- rapport chiffré
def en_csv(lignes):
    f = io.StringIO()
    w = csv.DictWriter(f, COLONNES, delimiter=";", extrasaction="ignore")
    w.writeheader()
    # Une cellule qui commence par = + - @ serait lue comme une formule par Excel
    w.writerows({k: ("'" + str(x) if str(x)[:1] in "=+-@" else x) for k, x in l.items()} for l in lignes)
    return "\ufeff" + f.getvalue()


def chiffrer(contenu, mot_de_passe):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    sel, iv, tours = secrets.token_bytes(16), secrets.token_bytes(12), 600_000
    k = PBKDF2HMAC(hashes.SHA256(), 32, sel, tours).derive(mot_de_passe.encode())
    b64 = lambda x: base64.b64encode(x).decode()
    return {"sel": b64(sel), "iv": b64(iv), "tours": tours, "contenu": b64(AESGCM(k).encrypt(iv, contenu.encode(), None))}


def main():
    mdp = os.environ.get("CONTROLE_MOT_DE_PASSE", "")
    if mdp and len(mdp) < MOT_DE_PASSE_MIN:
        raise SystemExit(f"CONTROLE_MOT_DE_PASSE est trop court : {MOT_DE_PASSE_MIN} caractères au moins.")
    lire = lambda nom: json.loads((DATA / nom).read_text(encoding="utf-8"))
    pro, osm, jour = lire("professionnels.json"), lire("osm.json")["fiches"], datetime.date.today()
    try:
        annonces, panne = lire_bodacc(jour), ""
    except (requests.RequestException, ValueError) as e:
        annonces, panne = [], f"Annonces légales non vérifiées ce mois-ci (BODACC : {type(e).__name__})."
    lignes, resume = controler(pro["fiches"], osm, Referentiel(), jour, annonces)
    print(f"# Contrôle du {jour:%d/%m/%Y}\n")
    print("\n".join(f"- {k} : {n}" for k, n in resume.items()))
    if panne:
        print("\n" + panne)
    if not mdp:
        print("\nRapport détaillé non créé : ajouter le secret CONTROLE_MOT_DE_PASSE (voir MODE_EMPLOI.md).")
        return
    contenu = json.dumps({"date": f"{jour:%d/%m/%Y}", "resume": resume, "panne": panne, "lignes": lignes, "csv": en_csv(lignes)}, ensure_ascii=False)
    page = (Path(__file__).parent / "rapport.html").read_text(encoding="utf-8")
    (DATA / "controle.html").write_text(page.replace('"__COFFRE__"', json.dumps(chiffrer(contenu, mdp))), encoding="utf-8")


if __name__ == "__main__":
    main()
