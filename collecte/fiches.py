# -*- coding: utf-8 -*-
"""
D'un établissement SIRENE à une fiche publiable.

Règles de protection :
  1. diffusion : seuls les établissements ET entreprises au statut « O » sont gardés. Statut absent ou
     partiel (« P ») : exclus. On ne compte pas sur le masquage de l'Insee.
  2. retraits : les SIREN de la variable RETRAITS (secret du dépôt) sont exclus.
  3. entrepreneurs individuels : l'adresse n'est publiée que pour un métier exercé dans un local ouvert
     au public (colonne local_public). Sinon, la commune seule, et l'adresse n'est transmise à aucun service.
"""
import re

EI = "1000"
PETITS_MOTS = {"de", "du", "des", "la", "le", "les", "l", "d", "sur", "sous", "en", "aux", "au", "et", "a", "à"}
TYPES_VOIE = {
    "ALL": "Allée", "AV": "Avenue", "BD": "Boulevard", "CAR": "Carrefour", "CHE": "Chemin", "CHS": "Chaussée",
    "CITE": "Cité", "COR": "Corniche", "CRS": "Cours", "DOM": "Domaine", "DSC": "Descente", "ECA": "Écart",
    "ESP": "Esplanade", "FG": "Faubourg", "GR": "Grande Rue", "HAM": "Hameau", "HLE": "Halle", "IMP": "Impasse",
    "LD": "Lieu-dit", "LOT": "Lotissement", "MAR": "Marché", "MTE": "Montée", "PARC": "Parc", "PAS": "Passage",
    "PL": "Place", "PLN": "Plaine", "PLT": "Plateau", "PRO": "Promenade", "PRV": "Parvis", "QUA": "Quartier",
    "QUAI": "Quai", "RES": "Résidence", "RLE": "Ruelle", "ROC": "Rocade", "RPT": "Rond-point", "RTE": "Route",
    "RUE": "Rue", "SEN": "Sente", "SQ": "Square", "TPL": "Terre-plein", "TRA": "Traverse", "VLA": "Villa",
    "VLGE": "Village", "ZA": "ZA", "ZAC": "ZAC", "ZI": "ZI"}


def v(x):
    return "" if x is None or str(x) in ("None", "[ND]") else str(x).strip()


def casse(t, debut=True):
    """« DE LA MER » -> « De la Mer »."""
    sortie, premier = [], debut
    for m in re.split(r"(\s+|')", t):
        if m.strip() and m != "'":
            m = "-".join(p if p in PETITS_MOTS and not (premier and k == 0) else p[:1].upper() + p[1:]
                         for k, p in enumerate(m.lower().split("-")))
            premier = False
        sortie.append(m)
    return "".join(sortie)


def adresse_lisible(a):
    tv = v(a.get("typeVoieEtablissement"))
    tv = TYPES_VOIE.get(tv.upper(), tv.title())
    voie = casse(v(a.get("libelleVoieEtablissement")), debut=not tv)
    if tv and voie.lower().startswith(tv.lower()):
        tv = ""
    return " ".join(filter(None, [v(a.get("numeroVoieEtablissement")), v(a.get("indiceRepetitionEtablissement")), tv, voie]))


def periode_courante(e):
    periodes = e.get("periodesEtablissement") or [{}]
    return next((p for p in periodes if not p.get("dateFin")), periodes[0])


def motif_exclusion(e, retraits=frozenset()):
    """Pourquoi un établissement n'est pas publiable ; chaîne vide s'il l'est."""
    ul = e.get("uniteLegale") or {}
    if periode_courante(e).get("etatAdministratifEtablissement") != "A":
        return "fermé"
    if e.get("statutDiffusionEtablissement") != "O" or ul.get("statutDiffusionUniteLegale") != "O":
        return "diffusion partielle"
    if v(e.get("siren")) in retraits or v(e.get("siret"))[:9] in retraits:
        return "retrait demandé"
    return ""


def adresse_publiable(ei, metiers, enseigne, ref):
    """L'adresse exacte peut-elle être publiée ? Toujours pour une société ou une association."""
    if not ei:
        return True
    niveaux = {ref.metiers[m]["local_public"] for m in metiers}
    if "non" in niveaux or not niveaux:          # un seul métier exercé chez le client suffit à protéger le domicile
        return False
    return niveaux == {"oui"} or bool(enseigne)


def noms(e):
    """Tous les noms connus d'un établissement ; le premier est celui qui est affiché."""
    ul, p = e.get("uniteLegale") or {}, periode_courante(e)
    personne = " ".join(filter(None, [v(ul.get("prenomUsuelUniteLegale") or ul.get("prenom1UniteLegale")),
                                      v(ul.get("nomUsageUniteLegale")) or v(ul.get("nomUniteLegale"))]))
    return list(dict.fromkeys(filter(None, [
        v(p.get("enseigne1Etablissement")), v(p.get("denominationUsuelleEtablissement")),
        v(ul.get("denominationUsuelle1UniteLegale")), v(ul.get("denominationUniteLegale")), personne])))


def metiers_sirene(e, ref):
    """{métier: {confiance, source}} d'après SIRENE et les décisions du service."""
    metiers = {m: {"confiance": c, "source": "SIRENE"}
               for m, c in ref.metiers_naf(periode_courante(e), e.get("periodesEtablissement") or []).items()}
    return ref.appliquer_validations(v(e.get("siret")), metiers)


def creer_fiche(e, metiers, ref, communes):
    """Fiche publiable, ou None si aucun métier n'est sûr. metiers : {métier: {confiance, source}}."""
    ul, p, a = e.get("uniteLegale") or {}, periode_courante(e), e.get("adresseEtablissement") or {}
    surs = {m: x["source"] for m, x in metiers.items() if x["confiance"] == "sur"}
    nom, code = (noms(e) or [""])[0], v(a.get("codeCommuneEtablissement"))
    if not surs or not nom:
        return None
    ei = v(ul.get("categorieJuridiqueUniteLegale")) == EI
    enseigne = v(p.get("enseigne1Etablissement")) or v(p.get("denominationUsuelleEtablissement"))
    fiche = {"siret": v(e.get("siret")), "nom": casse(nom) if nom.isupper() else nom, "metiers": surs,
             "commune": communes.get(code, ""), "code_commune": code, "ei": ei, "position": "commune",
             "sources": {"identite": "SIRENE"}}
    if adresse_publiable(ei, surs, enseigne, ref):
        fiche.update(position="adresse", adresse=adresse_lisible(a), code_postal=v(a.get("codePostalEtablissement")),
                     complement_adresse=v(a.get("complementAdresseEtablissement")),
                     _x=v(a.get("coordonneeLambertAbscisseEtablissement")),
                     _y=v(a.get("coordonneeLambertOrdonneeEtablissement")))
    return fiche
