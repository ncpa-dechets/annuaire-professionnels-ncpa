# -*- coding: utf-8 -*-
"""
Enrichissement des fiches par d'autres sources ouvertes.

  ADEME, entreprises RGE          qualifications, métiers de la rénovation énergétique, téléphone, site
  ADEME, économie circulaire      réparation, occasion, réemploi, téléphone, site
  Agence Bio                      certification biologique
  OpenStreetMap                   horaires, téléphone, site ; gardés à part (licence ODbL)

Rapprochement : par SIRET, sinon par nom ET adresse dans la même commune. Les cas incertains ne sont jamais
fusionnés : ils vont dans a_verifier_sources.csv. Un professionnel refusé (diffusion partielle, retrait) ne revient
pas par une autre source. Les courriels ne sont ni publiés ni conservés.
"""
import collections
import csv
import datetime
import difflib
import io
import json
import re
import time
from urllib.parse import urlparse

import requests

from fiches import adresse_lisible, noms, v
from localisation import dans_commune, emprise, meme_voie, mots

RGE = "https://data.ademe.fr/data-fair/api/v1/datasets/liste-des-entreprises-rge-2/lines"
CIRCULAIRE = "https://www.data.gouv.fr/api/1/datasets/r/0e864a1c-b147-4549-a2dd-0b918e70c53c"
BIO = "https://www.data.gouv.fr/api/1/datasets/r/657789db-d349-4554-aef6-eabde4bd1c57"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]      # serveurs publics, essayés tour à tour
AGENT = {"User-Agent": "annuaire-professionnels (collecte)"}
S_RGE, S_CIRC, S_BIO, S_OSM = "ADEME, RGE", "ADEME, économie circulaire", "Agence Bio", "OpenStreetMap"
ACTEURS_EXCLUS = {"pav_public", "pav_prive", "pav_ponctuel", "decheterie", "collectivite", "plateforme_inertes"}
FORMES = {"sarl", "sas", "sasu", "eurl", "sa", "sci", "snc", "ei", "eirl", "earl", "gaec", "scea", "ets", "etablissements",
          "entreprise", "monsieur", "madame", "m", "mr", "mme", "et", "de", "la", "le", "les", "l", "d", "du", "des"}
RESERVE_JOURS = 15           # au-delà, les données d'une source en panne ne sont plus reprises
DISTANCE_OSM = 100          # mètres


def log(m):
    print(m, flush=True)


# --------------------------------------------------------------------------- nettoyage
def telephone(t):
    """« +33 2 31 00 00 00 » -> « 02 31 00 00 00 » ; chaîne vide si le numéro n'est pas français et complet."""
    c = re.sub(r"[^\d+]", "", re.split(r"[;/,]", str(t or ""))[0])
    c = re.sub(r"^(\+33|0033)0?", "0", c)
    return " ".join(re.findall("..", c)) if re.fullmatch(r"0[1-9]\d{8}", c) else ""


def site(t):
    t = str(t or "").strip()
    if t and "://" not in t:
        t = "https://" + t
    u = urlparse(t)
    return t if u.scheme in ("http", "https") and "." in u.netloc and not re.search(r"[\s<>\"']", t) and "@" not in u.netloc else ""


def contacts(tel, web, source):
    return {k: {"valeur": x, "source": source} for k, x in (("telephone", telephone(tel)), ("site", site(web))) if x}


def cle_nom(t):
    return [m for m in mots(t) if m not in FORMES]


def meme_nom(a, b):
    a, b = cle_nom(a), cle_nom(b)
    if not a or not b or max(map(len, a)) < 3:
        return False
    return set(a) == set(b) or difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio() >= 0.9


# --------------------------------------------------------------------------- lecture
def lire_rge(cps):
    lignes = {}
    for cp in cps:
        url, params = RGE, {"q": cp, "size": 1000}
        while url:
            r = requests.get(url, params=params, headers=AGENT, timeout=60)
            r.raise_for_status()
            d = r.json()
            for x in d.get("results") or []:
                if str(x.get("code_postal") or "").strip() == cp:
                    x = {k: y for k, y in x.items() if not k.startswith("_") and k != "email"}
                    lignes[json.dumps(x, sort_keys=True)] = x
            url, params = d.get("next"), None
    return list(lignes.values())


def lire_csv(url, garder):
    with requests.get(url, headers=AGENT, timeout=300, stream=True) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        texte = io.TextIOWrapper(r.raw, encoding="utf-8-sig", errors="replace", newline="")
        entete = texte.readline()
        sep = max(",;\t", key=entete.count)
        champs = next(csv.reader([entete], delimiter=sep))
        return [x for x in csv.DictReader(texte, fieldnames=champs, delimiter=sep) if garder(x)]


# --------------------------------------------------------------------------- réserve
def sans_courriel(x):
    if isinstance(x, dict):
        return {k: sans_courriel(y) for k, y in x.items() if "mail" not in k.lower() and "courriel" not in k.lower()}
    return [sans_courriel(y) for y in x] if isinstance(x, list) else x


def lire_ou_reprendre(nom, lire, dossier, jour):
    """(lignes, date de reprise ou None). Une source en panne est remplacée par sa dernière lecture réussie, si elle est récente."""
    f = dossier / ("source_" + re.sub(r"\W+", "_", nom) + ".json") if dossier else None
    try:
        lignes = sans_courriel(lire())
    except Exception:
        if not f or not f.exists():
            raise
        garde = json.loads(f.read_text(encoding="utf-8"))
        if (jour - datetime.date.fromisoformat(garde["date"])).days > RESERVE_JOURS:
            raise
        return garde["lignes"], garde["date"]
    if f:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"date": jour.isoformat(), "lignes": lignes}, ensure_ascii=False), encoding="utf-8")
    return lignes, None


# --------------------------------------------------------------------------- interprétation
def _norm(t):
    return " ".join(str(t or "").split()).lower()


def metiers_source(ref, source, valeurs):
    table = collections.defaultdict(set)
    for r in ref.sources:
        if r["source"] == source:
            table[_norm(r["valeur"])].add(r["metier"])
    res = set()
    for x in filter(None, map(_norm, valeurs)):
        res |= table[x] | table["*"]
    return res


def en_cours(date, jour):
    """Une qualification est ignorée si sa date de fin est dépassée ou illisible."""
    try:
        return datetime.date.fromisoformat(str(date or "")[:10]) >= jour
    except ValueError:
        return False


def interpreter_rge(r, ref, jour):
    if not en_cours(r.get("lien_date_fin"), jour):
        return None
    return {"source": S_RGE, "siret": r.get("siret"), "nom": r.get("nom_entreprise"), "adresse": r.get("adresse"),
            "commune": r.get("commune"), "metiers": metiers_source(ref, "rge", [r.get("domaine")]),
            "contacts": contacts(r.get("telephone"), r.get("site_internet"), S_RGE),
            "certification": {"type": "RGE", "domaine": r.get("domaine"), "organisme": r.get("organisme"),
                              "qualification": r.get("nom_qualification"), "fin": str(r.get("lien_date_fin"))[:10]}}


def interpreter_circulaire(r, ref):
    if r.get("type_dacteur") in ACTEURS_EXCLUS or "professionnels" == _norm(r.get("public_accueilli")):
        return None
    m = metiers_source(ref, "type", str(r.get("type_de_services") or "").split("|"))
    for action in ("reparer", "acheter", "louer"):
        m |= metiers_source(ref, action, str(r.get(action) or "").split("|"))
    if not m:
        return None                                          # point de collecte, boîte à lire, bibliothèque…
    labels = [{"type": lib} for cle, lib in (("reparacteur", "Répar'Acteurs"), ("qualirepar", "QualiRépar"))
              if cle in str(r.get("qualites_et_labels") or "").split("|")]
    return {"source": S_CIRC, "siret": r.get("siret"), "nom": r.get("nom_commercial") or r.get("nom"), "adresse": r.get("adresse"),
            "commune": r.get("ville"), "metiers": m, "contacts": contacts(r.get("telephone"), r.get("site_web"), S_CIRC),
            "certifications": [{**x, "paternite": r.get("paternite")} for x in labels], "paternite": r.get("paternite")}


def interpreter_bio(r):
    return {"source": S_BIO, "siret": r.get("SIRET"), "nom": r.get("DENOMINATION"), "adresse": "", "commune": "", "metiers": set(),
            "contacts": {}, "certification": {"type": "Agriculture biologique", "organisme": r.get("ORGANISME CERTIFICATEUR"),
                                             "activites": r.get("ACTIVITES")}}


# --------------------------------------------------------------------------- rapprochement
class Index:
    def __init__(self, gardes, refuses, communes):
        self.gardes, self.refuses = gardes, refuses
        self.noms_communes = {tuple(mots(nom)): code for code, nom in communes.items()}
        self.par_commune = collections.defaultdict(list)
        for siret, e in gardes.items():
            a = e.get("adresseEtablissement") or {}
            self.par_commune[v(a.get("codeCommuneEtablissement"))].append((siret, noms(e), adresse_lisible(a)))

    def commune(self, nom):
        m = tuple("saint" if x == "st" else x for x in mots(nom))
        return self.noms_communes.get(m)

    def chercher(self, x):
        """(siret, manière) ; siret vide si le professionnel n'est pas reconnu avec certitude."""
        siret = re.sub(r"\D", "", str(x.get("siret") or ""))
        if siret in self.gardes:
            return siret, "siret"
        if siret in self.refuses:
            return "", "refusé"
        candidats = [s for s, ns, adr in self.par_commune.get(self.commune(x.get("commune")), [])
                     if any(meme_nom(x.get("nom"), n) for n in ns) and adr and x.get("adresse") and meme_voie(adr, str(x["adresse"]))]
        if len(candidats) == 1:
            return candidats[0], "nom et adresse"
        return "", "plusieurs correspondances" if candidats else "absent de SIRENE ou nom différent"


def fusionner(res, siret, x):
    f = res.setdefault(siret, {"metiers": {}, "certifications": [], "contacts": {}})
    for m in sorted(x["metiers"]):
        f["metiers"].setdefault(m, x["source"])
    for c in x.get("certifications") or ([x["certification"]] if x.get("certification") else []):
        c = {**{k: y for k, y in c.items() if y}, "source": x["source"]}
        if c not in f["certifications"]:
            f["certifications"].append(c)
    for k, y in x["contacts"].items():
        f["contacts"].setdefault(k, {**y, **({"paternite": x["paternite"]} if x.get("paternite") else {})})


def rapprocher(entrees, index):
    """(enrichissements par SIRET, non reconnus, bilan) pour une source."""
    res, non_reconnus, bilan = {}, {}, collections.Counter(lignes=len(entrees))
    for x in entrees:
        siret, maniere = index.chercher(x)
        if siret:
            fusionner(res, siret, x)
            bilan[f"rapprochées par {maniere}"] += 1
        elif maniere == "refusé":
            bilan["écartées (fermé, diffusion partielle ou retrait)"] += 1
        else:
            cle = (x["source"], str(x.get("nom")), str(x.get("commune")))
            n = non_reconnus.setdefault(cle, {"source": x["source"], "nom": x.get("nom"), "commune": x.get("commune"),
                                             "metiers": set(), "motif": maniere})
            n["metiers"] |= x["metiers"]
    bilan["professionnels reconnus"], bilan["à vérifier"] = len(res), len(non_reconnus)
    return res, [{**n, "metiers": ", ".join(sorted(n["metiers"]))} for n in non_reconnus.values()], dict(bilan)


def enrichir(gardes, refuses, ref, gj, jour=None, dossier=None):
    jour = jour or datetime.date.today()
    communes = {f["properties"]["code"]: f["properties"]["nom"] for f in gj["features"]}
    cps = sorted({cp for f in gj["features"] for cp in f["properties"]["codesPostaux"]})
    index = Index(gardes, refuses, communes)
    sur_place = lambda x: index.commune(x.get("commune")) is not None

    # Chaque source : comment la lire, puis comment l'interpréter
    lectures = {
        S_RGE: (lambda: lire_rge(cps), lambda l: [y for y in (interpreter_rge(x, ref, jour) for x in l if sur_place(x)) if y]),
        S_CIRC: (lambda: lire_csv(CIRCULAIRE, lambda x: x.get("code_commune") in communes),
                 lambda l: [y for y in (interpreter_circulaire(x, ref) for x in l) if y]),
        # Le fichier Bio ne donne que le code postal du siège : seuls les SIRET reconnus sont gardés
        S_BIO: (lambda: lire_csv(BIO, lambda x: x.get("SIRET") in gardes),
                lambda l: [interpreter_bio(x) for x in l if x.get("SIRET") in gardes]),
    }
    total, non_reconnus, bilan = {}, [], {}
    for nom, (lire, interpreter) in lectures.items():
        try:
            lignes, reprise = lire_ou_reprendre(nom, lire, dossier, jour)
            res, nr, bilan[nom] = rapprocher(interpreter(lignes), index)
            if reprise:
                bilan[nom]["source en panne, données reprises du"] = reprise
        except Exception as e:                    # une source en panne ne bloque pas les autres
            bilan[nom] = {"erreur": f"{type(e).__name__} {str(e)[:120]}"}
            continue
        non_reconnus += nr
        for siret, f in res.items():
            t = total.setdefault(siret, {"metiers": {}, "certifications": [], "contacts": {}})
            t["certifications"] += f["certifications"]
            for k in ("metiers", "contacts"):
                t[k] = {**f[k], **t[k]}
    return total, non_reconnus, bilan


# --------------------------------------------------------------------------- OpenStreetMap
def interroger_osm(q, essais=3, pause=30):
    """Les serveurs publics sont souvent saturés : plusieurs serveurs, plusieurs essais."""
    erreurs = []
    for k in range(essais):
        for url in OVERPASS:
            try:
                r = requests.post(url, data={"data": q}, headers=AGENT, timeout=180)
                r.raise_for_status()
                return r.json()["elements"]
            except (requests.RequestException, ValueError, KeyError) as e:
                erreurs.append(f"{urlparse(url).netloc} : {type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}")
        time.sleep(pause * (k + 1))
    raise RuntimeError(" ; ".join(erreurs[-len(OVERPASS):]))


def _metres(la1, lo1, la2, lo2):
    return (((la1 - la2) * 111200) ** 2 + ((lo1 - lo2) * 72700) ** 2) ** 0.5       # à la latitude du territoire


def completer_osm(fiches, gj, jour=None, dossier=None):
    """{siret: compléments}. Seules les fiches dont l'adresse est publiée sont comparées à OpenStreetMap."""
    o, s, e, n = emprise(gj, marge=0)
    zone = f"({s},{o},{n},{e})"
    q = (f'[out:json][timeout:120];(nwr["shop"]["name"]{zone};nwr["craft"]["name"]{zone};'
         f'nwr["amenity"~"^(fuel|driving_school|car_rental|car_wash|pharmacy)$"]["name"]{zone};);out center tags;')
    try:
        elements, reprise = lire_ou_reprendre(S_OSM, lambda: interroger_osm(q), dossier, jour or datetime.date.today())
    except Exception as x:
        return {}, {"erreur": str(x)[:300]}
    geoms = [f["geometry"] for f in gj["features"]]
    placees = [f for f in fiches if f["position"] == "adresse"]
    par_siret, res, bilan = {f["siret"]: f for f in placees}, {}, collections.Counter()
    for el in elements:
        p, t = el.get("center") or el, el.get("tags") or {}
        if "lat" not in p or not any(dans_commune(p["lat"], p["lon"], g) for g in geoms):
            continue
        bilan["lieux"] += 1
        siret = re.sub(r"\D", "", t.get("ref:FR:SIRET", ""))
        trouves = [par_siret[siret]] if siret in par_siret else [
            f for f in placees if meme_nom(t["name"], f["nom"]) and _metres(p["lat"], p["lon"], f["lat"], f["lon"]) <= DISTANCE_OSM]
        if len(trouves) != 1:
            continue
        bilan["reconnus"] += 1
        x = {"telephone": telephone(t.get("phone") or t.get("contact:phone")), "site": site(t.get("website") or t.get("contact:website")),
             "horaires": t.get("opening_hours", "")}
        x = {k: y for k, y in x.items() if y}
        for k in x:
            bilan[f"avec {k}"] += 1
        if x:
            res[trouves[0]["siret"]] = {**x, "osm": f"{el['type']}/{el['id']}"}
    if reprise:
        bilan["source en panne, données reprises du"] = reprise
    return res, dict(bilan)
