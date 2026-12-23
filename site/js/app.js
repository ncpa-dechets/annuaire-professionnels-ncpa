/* L'annuaire : état de la page (gardé dans l'adresse, donc partageable), accueil, liste, filtres et fiches. */
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const pluriel = (n, mot, mots) => `${n.toLocaleString("fr-FR")} ${n > 1 ? mots || mot + "s" : mot}`;
  const alpha = (a, b) => a.nom.localeCompare(b.nom, "fr", { sensitivity: "base", numeric: true });
  const lienSur = u => /^https?:\/\//i.test(u || "") ? u : "";
  const km = d => d < 1 ? "moins de 1 km" : Math.round(d) + " km";

  let D, moteur, metiers, categories, communes, parSiret;
  let E = {}, moi = null, trouves = [], affiches = [], nbAffiches = 0, cleCarte = null, panneau = "liste", retourPanneau = "liste", rang = -1;

  /* ---- État dans l'adresse : #cat=habitat&metier=plombier&ou=14225 ---- */
  const CLES = ["vue", "q", "cat", "metier", "ou", "rayon", "label", "tel", "horaires", "zone", "fiche"];
  function lire() {
    const p = new URLSearchParams(location.hash.slice(1)), e = {};
    CLES.forEach(k => { if (p.get(k)) e[k] = p.get(k); });
    if (e.metier && !metiers[e.metier]) delete e.metier;
    if (e.cat && !categories[e.cat]) delete e.cat;
    if (e.ou && e.ou !== "moi" && e.ou !== "tout" && !communes[e.ou]) delete e.ou;
    if (e.fiche && !parSiret[e.fiche]) delete e.fiche;
    return e;
  }
  const lien = e => "#" + new URLSearchParams(CLES.filter(k => e[k]).map(k => [k, e[k]])).toString();
  function aller(change, remplacer) {
    // On part de l'adresse, pas de E : juste après un clic sur un lien, E n'est pas encore à jour.
    const ici = lire(), h = lien({ ...ici, ...change });
    if (remplacer) { history.replaceState(null, "", h); rendre(); }
    else if (h === lien(ici)) rendre();
    else location.hash = h;
  }
  const surAccueil = e => !["vue", "q", "cat", "metier", "ou", "fiche"].some(k => e[k]);
  const surDomaine = e => e.vue === "domaine" && !!e.cat && e.ou !== "moi" && !["q", "metier", "fiche"].some(k => e[k]);
  const sansCarte = e => surAccueil(e) || surDomaine(e);

  /* ---- Calcul des résultats ---- */
  function lieuChoisi(r) {
    if (E.ou === "moi") return moi ? { point: moi, codes: [], moi: true } : null;
    const codes = E.ou === "tout" ? [] : E.ou ? [E.ou] : (r ? r.communes : []);
    if (!codes.length) return null;
    const c = codes.map(x => communes[x]);
    return { codes, point: { lat: c.reduce((s, x) => s + x.lat, 0) / c.length, lon: c.reduce((s, x) => s + x.lon, 0) / c.length }, nom: c.map(x => x.nom).join(" ou ") };
  }
  const rayon = l => E.rayon !== undefined ? +E.rayon : (l && l.moi ? 999 : CONFIG.rayon);
  const passeOptions = f => (!E.label || f.certifications) && (!E.tel || f.telephone) && (!E.horaires || f.horaires);

  function calculer() {
    const r = E.q ? moteur.chercher(E.q) : null, l = lieuChoisi(r), max = rayon(l);
    let base = D.fiches;
    if (r && !r.vide) base = base.filter(f => r.scores.has(f.siret));
    if (E.cat) base = base.filter(f => f.metiers.some(m => metiers[m].categories.includes(E.cat)));
    const dansLieu = [];
    for (const f of base) {
      let d = null, groupe = 0;
      if (l) {
        d = Recherche.distance(l.point, f);
        if (!l.codes.includes(f.code_commune)) { if (d > max) continue; groupe = l.moi ? 0 : 1; }
      }
      dansLieu.push({ f, d, groupe, s: r && r.scores ? r.scores.get(f.siret) : 0 });
    }
    const avecMetier = dansLieu.filter(x => !E.metier || x.f.metiers.includes(E.metier));
    const res = avecMetier.filter(x => passeOptions(x.f));
    res.sort((a, b) => a.groupe - b.groupe || (l && (a.groupe || l.moi) ? a.d - b.d : 0) || b.s - a.s || alpha(a.f, b.f));
    return { r, l, dansLieu, avecMetier, res };
  }

  /* ---- Accueil ---- */
  function accueil() {
    $("categories").innerHTML = D.categories.map(c => {
      const fs = D.fiches.filter(f => f.metiers.some(m => metiers[m].categories.includes(c.id)));
      const ms = D.metiers.filter(m => m.categories.includes(c.id)).map(m => ({ m, n: fs.filter(f => f.metiers.includes(m.id)).length }))
        .filter(x => x.n).sort((a, b) => b.n - a.n);
      const exemples = ms.slice(0, 3).map((x, i) => i ? x.m.libelle[0].toLowerCase() + x.m.libelle.slice(1) : x.m.libelle).join(", ") + (ms.length > 3 ? "…" : "");
      return `<li><a class="categorie" href="${lien({ vue: "domaine", cat: c.id })}"><span class="pastille">${icone(c.id, 34)}</span>
        <span class="nom">${esc(c.libelle)}</span><span class="nb">${pluriel(fs.length, "professionnel")}</span><span class="exemples">${esc(exemples)}</span></a></li>`;
    }).join("");
    const date = new Date(D.date + "T12:00:00").toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
    $("pied").innerHTML = `<p>${pluriel(D.fiches.length, "professionnel")} dans ${D.communes.length} communes. Informations du ${date}.</p>
      <p>Cet annuaire est établi à partir de données publiques : répertoire SIRENE (Insee), ADEME (certifications RGE et « Que faire de mes objets &amp; déchets »), Agence Bio et <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> (licence ODbL). Il ne constitue pas une recommandation de la collectivité et peut comporter des oublis.</p>
      ${window.DONNEES ? "" : `<p><a href="informations.html${esc(location.search)}">Sources et données personnelles</a></p>`}
      ${CONFIG.contact ? `<p><a href="${courriel("Annuaire : ajouter un professionnel", "Nom du professionnel :\nActivité :\nCommune :\nTéléphone ou site :\n\nVous êtes ce professionnel ? (oui / non)")}">Proposer l'ajout d'un professionnel</a></p>` : ""}`;
  }

  /* ---- Page d'un domaine : ses métiers, avant la carte ---- */
  function domaine() {
    const c = calculer(), lieu = c.l ? { ou: E.ou } : {};
    const ms = D.metiers.filter(m => m.categories.includes(E.cat)).map(m => ({ m, n: c.dansLieu.filter(x => x.f.metiers.includes(m.id)).length })).filter(x => x.n).sort((a, b) => b.n - a.n);
    const n = c.dansLieu.length, ou = c.l ? `à ${c.l.nom} et à moins de ${rayon(c.l)} km` : "sur tout le territoire";
    $("domaine-contenu").innerHTML = `<div class="tete-domaine"><span class="pastille">${icone(E.cat, 34)}</span>
      <div><h1 id="t-domaine" tabindex="-1">${esc(categories[E.cat].libelle)}</h1><p role="status">${n ? pluriel(n, "professionnel") : "Aucun professionnel"} ${esc(ou)}</p></div>
      ${n ? `<a class="principal" href="${lien({ cat: E.cat, ...lieu })}">${icone("carte", 18)}Tout voir sur la carte</a>` : `<a class="bouton" href="${lien({ vue: "domaine", cat: E.cat })}">Chercher sur tout le territoire</a>`}</div>
      ${n ? `<h2>De quoi avez-vous besoin ?</h2>
      <ul class="besoins">${ms.map(x => `<li><a href="${lien({ cat: E.cat, metier: x.m.id, ...lieu })}"><span class="nom">${esc(x.m.libelle)}</span><span class="nb">${x.n}<span class="cache"> ${x.n > 1 ? "professionnels" : "professionnel"}</span></span>
        <span class="exemples">${esc(x.m.exemples[0].toUpperCase() + x.m.exemples.slice(1))}</span></a></li>`).join("")}</ul>
      <p class="note">Les exemples décrivent le métier en général. Chaque professionnel ne propose pas forcément tout : contactez-le pour vérifier.</p>` : ""}`;
  }

  const courriel = (objet, corps) => esc(`mailto:${CONFIG.contact}?subject=${encodeURIComponent(objet)}&body=${encodeURIComponent(corps)}`);

  /* ---- Liste ---- */
  const activites = f => f.metiers.map(m => metiers[m].libelle).join(" · ");
  const ouEst = f => f.adresse ? `${f.adresse}, ${f.commune}` : f.commune;
  const labels = f => [...new Set((f.certifications || []).map(c => c.type))];

  function ligne({ f, d, groupe }, l) {
    const signes = labels(f).map(t => `<span class="signe label">${icone("label", 15)}${esc(t)}</span>`);
    if (f.telephone) signes.push(`<span class="signe">${icone("telephone", 14)}Téléphone</span>`);
    if (f.horaires) signes.push(`<span class="signe">${icone("horaires", 14)}Horaires</span>`);
    const loin = l && (l.moi || groupe) ? `<span class="km">${f.position === "adresse" ? "" : "env. "}${km(d)}</span>` : "";
    return `<li><button type="button" class="pro" data-siret="${esc(f.siret)}"><span class="nom">${esc(f.nom)}</span>${loin}
      <span class="activite">${esc(activites(f))}</span><span class="ou">${esc(ouEst(f))}</span>
      ${signes.length ? `<span class="signes">${signes.join("")}</span>` : ""}</button></li>`;
  }

  function dessinerListe(l) {
    const tranche = affiches.slice(0, nbAffiches);
    let html = "";
    if (l && !l.moi) {
      const ici = tranche.filter(x => !x.groupe), autour = tranche.filter(x => x.groupe);
      const n = affiches.filter(x => !x.groupe).length;
      html += `<h2 class="groupe">À ${esc(l.nom)} (${n})</h2>` + (ici.length ? `<ul class="cartes">${ici.map(x => ligne(x, l)).join("")}</ul>` : `<p class="rien">Aucun professionnel trouvé dans la commune.</p>`);
      if (autour.length) html += `<h2 class="groupe">${rayon(l) > 100 ? "Ailleurs sur le territoire" : `À moins de ${rayon(l)} km`} (${affiches.length - n})</h2><ul class="cartes">${autour.map(x => ligne(x, l)).join("")}</ul>`;
    } else html = `<ul class="cartes">${tranche.map(x => ligne(x, l)).join("")}</ul>`;
    if (affiches.length > nbAffiches) html += `<button type="button" class="bouton suite" id="suite">Afficher la suite (${affiches.length - nbAffiches})</button>`;
    $("liste").innerHTML = html;
  }

  function aucun(c) {
    const b = [];
    if (E.label || E.tel || E.horaires) b.push(["Retirer les filtres", { label: "", tel: "", horaires: "" }]);
    if (E.zone) b.push(["Chercher hors de la zone affichée", { zone: "" }]);
    if (c.l && rayon(c.l) < 999) b.push(["Chercher sur tout le territoire", { rayon: "999" }]);
    if (E.metier) b.push(["Voir tous les métiers", { metier: "" }]);
    const inconnu = E.q && c.r && !c.r.vide && !c.r.scores.size && !c.r.metiers.length;
    $("liste").innerHTML = `<div class="rien"><p>${inconnu ? "Essayez avec un métier (« plombier »), un besoin (« réparer un vélo ») ou le nom d'un commerce." : "Aucun professionnel ne correspond à tous ces critères."}</p>
      ${b.map((x, i) => `<button type="button" class="bouton" data-assouplir="${i}">${x[0]}</button>`).join("")}
      <a class="bouton" href="#">Voir tous les domaines</a></div>`;
    $("liste").querySelectorAll("[data-assouplir]").forEach(x => x.addEventListener("click", () => aller(b[+x.dataset.assouplir][1])));
  }

  function filtres(c) {
    const nb = cle => c.avecMetier.filter(x => cle(x.f)).length;
    const cases = [["label", "Certifiés ou labellisés (RGE, QualiRépar, bio…)", nb(f => f.certifications)], ["tel", "Avec un numéro de téléphone", nb(f => f.telephone)],
      ["horaires", "Avec des horaires", nb(f => f.horaires)]];
    const actifs = ["label", "tel", "horaires", "zone"].filter(k => E[k]).length + (c.l && E.rayon !== undefined ? 1 : 0);
    $("nb-filtres").textContent = actifs ? `(${actifs})` : "";
    const r = c.l ? `<label class="rayon">Distance maximale<select id="f-rayon">${(c.l.moi ? [] : [[0, "Dans la commune"]]).concat([[5, "5 km"], [10, "10 km"], [20, "20 km"], [999, "Tout le territoire"]])
      .map(([v, t]) => `<option value="${v}"${v === rayon(c.l) ? " selected" : ""}>${t}</option>`).join("")}</select></label>` : "";
    const focus = document.activeElement && $("filtres-contenu").contains(document.activeElement) ? document.activeElement.id : "";
    $("filtres-contenu").innerHTML = r + cases.map(([k, t, n]) => `<label><input type="checkbox" id="f-${k}" data-filtre="${k}"${E[k] ? " checked" : ""}${n || E[k] ? "" : " disabled"}>${t}<small>${n}</small></label>`).join("") +
      `<label><input type="checkbox" id="f-zone" data-filtre="zone"${E.zone ? " checked" : ""}>Seulement la zone affichée sur la carte</label>`;
    if (focus && $(focus)) $(focus).focus();
  }

  function titre(c) {
    if (E.q && !(c.r && c.r.vide)) return `« ${E.q} »`;
    if (E.metier) return metiers[E.metier].libelle;
    if (E.cat) return categories[E.cat].libelle;
    return "Tous les professionnels";
  }

  function puces(c) {
    let ids = [];
    if (E.cat) ids = D.metiers.filter(m => m.categories.includes(E.cat)).map(m => m.id);
    else if (c.r && c.r.metiers.length > 1) ids = c.r.metiers;
    if (E.metier && !ids.includes(E.metier)) ids.unshift(E.metier);
    const n = Object.fromEntries(ids.map(id => [id, c.dansLieu.filter(x => passeOptions(x.f) && x.f.metiers.includes(id)).length]));
    ids = ids.filter(id => n[id] || id === E.metier);
    $("metiers").innerHTML = ids.length > 1 || E.metier ? ids.map(id => `<button type="button" class="puce" data-metier="${id}" aria-pressed="${id === E.metier}">${esc(metiers[id].libelle)} <small>${n[id]}</small></button>`).join("") : "";
  }

  function resultats() {
    const c = calculer();
    trouves = c.res;
    $("t-resultats").textContent = titre(c);
    $("vers-domaine").hidden = !E.cat;
    if (E.cat) { $("vers-domaine").textContent = categories[E.cat].libelle; $("vers-domaine").href = lien({ vue: "domaine", cat: E.cat, ou: c.l && !c.l.moi ? E.ou : "" }); }
    $("compris").textContent = c.r && c.r.metiers.length ? "Métier reconnu : " + c.r.metiers.slice(0, 3).map(m => metiers[m].libelle).join(", ") + (c.r.metiers.length > 3 ? "…" : "") : "";
    puces(c);
    filtres(c);
    const horsListe = E.fiche && !trouves.some(x => x.f.siret === E.fiche) ? [parSiret[E.fiche]] : [];   // lien direct vers une fiche
    const cle = lien({ ...E, fiche: horsListe.length ? E.fiche : "", zone: "", vue: "" }) + (moi ? moi.lat : "");
    const nouveau = cle !== cleCarte;
    if (nouveau) { Carte.montrer(trouves.map(x => x.f).concat(horsListe), !E.zone, c.l); cleCarte = cle; }
    Carte.position(E.ou === "moi" ? moi : null);
    affiches = E.zone ? trouves.filter(x => Carte.contient(x.f)) : trouves;
    nbAffiches = Math.max(CONFIG.parPage, nouveau ? 0 : nbAffiches);
    $("compte").textContent = affiches.length ? pluriel(affiches.length, "professionnel trouvé", "professionnels trouvés") : "Aucun résultat";
    if (affiches.length) dessinerListe(c.l); else aucun(c);
    return nouveau;
  }

  function legende(classes) {
    const p = trouves.some(x => x.f.position === "adresse"), s = trouves.some(x => x.f.position === "commune");
    $("legende").innerHTML = classes
      ? (classes.length ? `<strong>Professionnels par commune</strong><span class="echelle">${classes.map(c => `<span><i style="background:${c.teinte}"></i>${c.min === c.max ? c.min : `${c.min} à ${c.max}`}</span>`).join("")}</span><span>Cliquez sur une commune pour voir les adresses.</span>` : "")
      : (p ? '<span><i class="e"></i>Adresse du professionnel</span>' : "") + (s ? '<span><i class="s"></i>Situés à la commune, adresse non affichée</span>' : "");
    $("legende").hidden = !$("legende").innerHTML;
  }

  /* ---- Fiche ---- */
  const ORIGINES = { SIRENE: "activité déclarée au répertoire SIRENE", "Service NCPA": "activité vérifiée par le service" };
  function fiche(f) {
    const tel = f.telephone, web = lienSur(f.site), h = f.horaires && Recherche.horaires(f.horaires);
    const source = x => x === "OpenStreetMap" ? `<a href="https://www.openstreetmap.org/${esc(f.osm)}" target="_blank" rel="noopener">OpenStreetMap</a>` : esc(x);
    const actions = [];
    if (tel) actions.push(`<a class="principal" href="tel:${esc(tel.replace(/\s/g, ""))}">${icone("telephone", 18)}Appeler</a>`);
    if (web) actions.push(`<a class="bouton" href="${esc(web)}" target="_blank" rel="noopener">${icone("site", 18)}Site internet</a>`);
    if (f.position === "adresse") actions.push(`<a class="bouton" href="https://www.google.com/maps/dir/?api=1&amp;destination=${f.lat},${f.lon}" target="_blank" rel="noopener">${icone("itineraire", 18)}Itinéraire</a>`);
    if (!tel && !web && !D.demo) actions.push(`<a class="bouton" href="https://www.google.com/search?q=${encodeURIComponent(`${f.nom} ${f.commune} téléphone`)}" target="_blank" rel="noopener">${icone("chercher", 18)}Chercher ses coordonnées</a>`);
    const lieu = f.adresse
      ? `${esc(f.adresse)}${f.complement_adresse ? "<br>" + esc(f.complement_adresse) : ""}<br>${esc(f.code_postal || "")} ${esc(f.commune)}${f.position === "commune" ? "<br><small>Adresse non localisée : la carte montre seulement la commune.</small>" : f.approx ? "<br><small>Position approximative sur la carte.</small>" : ""}`
      : `${esc(f.commune)}<br><small>L'adresse n'est pas affichée. La carte montre seulement la commune.</small>`;
    const bloc = (ic, t) => `<div><dt>${icone(ic, 20)}</dt><dd>${t}</dd></div>`;
    const infos = [bloc("lieu", lieu)];
    if (tel) infos.push(bloc("telephone", `${esc(tel)}<br><small>Source : ${source(f.source_telephone)}</small>`));
    if (web) infos.push(bloc("site", `${esc(web.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, ""))}<br><small>Source : ${source(f.source_site)}</small>`));
    if (f.horaires) infos.push(bloc("horaires", `${h ? h.map(esc).join("<br>") : esc(f.horaires)}<br><small>Horaires indicatifs. Source : ${source("OpenStreetMap")}</small>`));

    const parType = new Map();
    (f.certifications || []).forEach(c => parType.set(c.type, [...(parType.get(c.type) || []), c]));
    const certifs = [...parType].map(([t, l]) => {
      const details = [...new Set(l.map(c => [c.domaine || c.qualification || (c.activites && [].concat(c.activites).join(", ")), c.fin && `jusqu'au ${new Date(c.fin.slice(0, 10) + "T12:00:00").toLocaleDateString("fr-FR")}`].filter(Boolean).join(", ")).filter(Boolean))];
      const org = [...new Set(l.map(c => c.organisme).filter(Boolean))].join(", ");
      const expl = { RGE: "Reconnu garant de l'environnement : condition pour la plupart des aides à la rénovation.", "QualiRépar": "Réparateur labellisé : peut appliquer le bonus réparation.", "Répar'Acteurs": "Artisan engagé dans la réparation (Chambre de métiers).", "Agriculture biologique": "Activité certifiée. Cela n'indique pas s'il y a une vente sur place." }[t];
      return `<div class="certif"><strong>${icone("label", 18)}${esc(t)}</strong>${expl ? `<p class="note">${expl}</p>` : ""}${details.length ? `<ul>${details.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}${org ? `<small>Certificateur : ${esc(org)}</small>` : ""}</div>`;
    }).join("");
    const pat = [...new Set([...(f.certifications || []), ...Object.values(f.contacts || {})].map(c => c.paternite).filter(Boolean))];
    const origines = f.metiers.map(m => `${metiers[m].libelle} : ${ORIGINES[f.origines[m]] || "source " + f.origines[m]}`);
    const corr = CONFIG.contact ? `<p><a href="${courriel(`Annuaire : corriger la fiche ${f.nom}`, `Fiche : ${f.nom}, ${f.commune} (SIRET ${f.siret})\n\nInformation à corriger, à ajouter ou à retirer :\n\n\nVous êtes ce professionnel ? (oui / non)`)}">Corriger, compléter ou retirer cette fiche</a></p>` : "";
    $("fiche").innerHTML = `<button type="button" class="retour" id="fermer">${icone("retour", 18)}Retour à la liste</button>
      <h1 id="t-fiche" tabindex="-1">${esc(f.nom)}</h1><p class="activites">${esc(activites(f))}</p>
      <div class="actions">${actions.join("")}</div><dl>${infos.join("")}</dl>
      ${certifs ? `<h2>Certifications et labels</h2>${certifs}` : ""}
      <div class="sources">${corr}<p>${origines.map(esc).join("<br>")}</p>
      ${D.demo ? "" : `<p>SIRET ${esc(f.siret)}, <a href="https://annuaire-entreprises.data.gouv.fr/etablissement/${esc(f.siret)}" target="_blank" rel="noopener">voir la fiche officielle</a></p>`}
      ${pat.length ? `<p>Que faire de mes objets &amp; déchets - ADEME (${esc(pat.join(", "))})</p>` : ""}</div>`;
    $("fermer").addEventListener("click", fermer);
  }
  function ouvrir(siret, depuis) {
    retourPanneau = depuis || panneau;
    changerPanneau("liste");
    aller({ fiche: siret });
  }
  function fermer() {
    const s = E.fiche;
    changerPanneau(retourPanneau);
    aller({ fiche: "" });
    requestAnimationFrame(() => setTimeout(() => { const b = document.querySelector(`.pro[data-siret="${s}"]`); if (b) { b.focus({ preventScroll: true }); b.scrollIntoView({ block: "center" }); } }, 0));
  }

  /* ---- Affichage général ---- */
  function changerPanneau(p) {
    panneau = p;
    $("resultats").dataset.panneau = p;
    $("bascule").innerHTML = p === "liste" ? icone("carte", 18) + "Voir la carte" : icone("liste", 18) + (E.fiche ? "Voir la fiche" : "Voir la liste");
  }

  function rendre() {
    const avant = E;
    E = lire();
    const debut = surAccueil(E);
    const dom = surDomaine(E);
    document.body.dataset.vue = debut ? "accueil" : dom ? "domaine" : "resultats";
    $("accueil").hidden = !debut;
    $("domaine").hidden = !dom;
    $("resultats").hidden = debut || dom;
    if (document.activeElement !== $("quoi")) $("quoi").value = E.q || "";
    $("ou").value = E.ou && E.ou !== "tout" ? E.ou : "";
    document.title = (E.fiche ? parSiret[E.fiche].nom + " | " : dom ? categories[E.cat].libelle + " | " : "") + "Les pros près de chez vous | Normandie-Cabourg-Pays d'Auge";
    if (debut) { cleCarte = null; return; }
    if (dom) {
      cleCarte = null;
      domaine();
      if (!surDomaine(avant) || avant.cat !== E.cat) { $("domaine").scrollTop = 0; $("t-domaine").focus({ preventScroll: true }); }
      return;
    }
    if (sansCarte(avant)) changerPanneau("liste");
    if (E.ou === "moi" && !moi) { localiser(); }
    const nouveau = resultats();
    $("fiche").hidden = !E.fiche;
    $("liste-vue").hidden = !!E.fiche;
    changerPanneau(panneau);
    if (E.fiche) {
      if (E.fiche !== avant.fiche) { fiche(parSiret[E.fiche]); $("volet").scrollTop = 0; $("t-fiche").focus({ preventScroll: true }); }
      Carte.activer(E.fiche, E.fiche !== avant.fiche || nouveau);
    } else {
      Carte.activer(null);
      if (nouveau) $("volet").scrollTop = 0;
    }
  }

  function message(t) { $("compte").textContent = t; }
  function localiser() {
    const echec = t => { aller({ ou: "tout" }, true); message(t); };
    if (!navigator.geolocation) return echec("Votre navigateur ne donne pas votre position. Choisissez une commune.");
    // La position reste dans le navigateur : elle n'est ni enregistrée, ni envoyée.
    navigator.geolocation.getCurrentPosition(p => {
      const ici = { lat: p.coords.latitude, lon: p.coords.longitude };
      const loin = Math.min(...D.communes.map(c => Recherche.distance(ici, c)));
      if (loin > 40) return echec("Vous êtes loin du territoire. Choisissez une commune pour voir les professionnels proches.");
      moi = ici; rendre();
    }, () => echec("Position non disponible. Autorisez-la dans votre navigateur ou choisissez une commune."), { timeout: 10000, maximumAge: 300000 });
  }

  /* Recherche : un lieu écrit dans la phrase l'emporte sur le menu « Où ? ». */
  function lancer(q) {
    fermerPropositions();
    q = q.trim();
    const l = q ? moteur.lieu(q) : { communes: [], pres: false };
    let ou = $("ou").value;
    if (l.pres) ou = "moi"; else if (l.communes.length === 1) ou = l.communes[0]; else if (l.communes.length) ou = "";
    if (l.communes.length && !l.reste) q = "";
    $("quoi").blur();
    if (!q && !ou && !surDomaine(E)) return aller(Object.fromEntries(CLES.map(k => [k, k === "vue" ? "tout" : ""])));
    aller({ vue: "", q, ou, cat: q ? "" : E.cat, metier: q ? "" : E.metier, fiche: "", zone: "", rayon: ou === E.ou ? E.rayon : "" });
    panneau = "liste";
    $("t-resultats").focus({ preventScroll: true });
  }

  /* ---- Propositions pendant la saisie ---- */
  let props = [];
  function proposer() {
    props = moteur.proposer($("quoi").value);
    rang = -1;
    $("propositions").innerHTML = props.map((p, i) => {
      const [ic, t, s] = p.type === "metier" ? [metiers[p.id].categories[0], metiers[p.id].libelle, p.communes.length ? "à " + p.communes.map(c => communes[c].nom).join(" ou ") : "Métier"]
        : p.type === "commune" ? ["lieu", communes[p.id].nom, "Commune"] : ["commerces", parSiret[p.id].nom, parSiret[p.id].commune];
      return `<li role="option" id="p${i}" data-i="${i}" aria-selected="false">${icone(ic, 18)}<span>${esc(t)}</span><small>${esc(s)}</small></li>`;
    }).join("");
    $("propositions").hidden = !props.length;
    $("quoi").setAttribute("aria-expanded", String(!!props.length));
    $("quoi").removeAttribute("aria-activedescendant");
  }
  function fermerPropositions() { props = []; rang = -1; $("propositions").hidden = true; $("quoi").setAttribute("aria-expanded", "false"); $("quoi").removeAttribute("aria-activedescendant"); }
  function choisir(i) {
    const p = props[i], vide = Object.fromEntries(CLES.map(k => [k, ""]));
    const ou = $("ou").value;
    fermerPropositions();
    $("quoi").blur();
    if (p.type === "metier") aller({ ...vide, metier: p.id, cat: metiers[p.id].categories[0], ou: p.communes.length === 1 ? p.communes[0] : ou });
    else if (p.type === "commune") aller({ ...vide, ou: p.id });
    else aller({ ...vide, q: parSiret[p.id].nom, ou: "tout", fiche: p.id });
  }

  function brancher() {
    $("recherche").addEventListener("submit", e => { e.preventDefault(); if (rang >= 0) choisir(rang); else lancer($("quoi").value); });
    $("quoi").addEventListener("input", proposer);
    $("quoi").addEventListener("keydown", e => {
      if (e.key === "Escape") return fermerPropositions();
      if (!props.length || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
      e.preventDefault();
      rang = (rang + (e.key === "ArrowDown" ? 1 : -1) + props.length + (rang < 0 && e.key === "ArrowUp" ? 1 : 0)) % props.length;
      $("propositions").querySelectorAll("li").forEach((x, i) => x.setAttribute("aria-selected", String(i === rang)));
      $("quoi").setAttribute("aria-activedescendant", "p" + rang);
      $("p" + rang).scrollIntoView({ block: "nearest" });
    });
    $("quoi").addEventListener("blur", () => setTimeout(fermerPropositions, 150));
    $("propositions").addEventListener("mousedown", e => { const x = e.target.closest("li"); if (x) { e.preventDefault(); choisir(+x.dataset.i); } });
    $("ou").addEventListener("change", () => {
      const v = $("ou").value;
      if (v === "moi") moi = null;
      const texte = E.q ? moteur.lieu(E.q).communes.length : 0;
      if (surAccueil(E) && !v) return;
      aller({ ou: v || (texte || surAccueil({ ...E, ou: "" }) ? "tout" : ""), rayon: "", fiche: "", zone: "" });
    });
    document.addEventListener("click", e => { if (e.target.closest('[data-aller="accueil"]')) { $("quoi").value = ""; } });
    $("metiers").addEventListener("click", e => { const b = e.target.closest("[data-metier]"); if (b) { const m = b.dataset.metier; aller({ metier: m === E.metier ? "" : m, vue: "tout" }); const n = m; setTimeout(() => { const x = document.querySelector(`.puce[data-metier="${n}"]`); if (x) x.focus(); }, 0); } });
    $("filtres-contenu").addEventListener("change", e => {
      const k = e.target.dataset.filtre;
      if (e.target.id === "f-rayon") aller({ rayon: e.target.value });
      else if (k) aller({ [k]: e.target.checked ? "1" : "" });
    });
    $("liste").addEventListener("click", e => {
      if (e.target.closest("#suite")) { const n = nbAffiches; nbAffiches += CONFIG.parPage; dessinerListe(calculer().l); const x = $("liste").querySelectorAll(".pro")[n]; if (x) x.focus(); return; }
      const b = e.target.closest(".pro");
      if (b) ouvrir(b.dataset.siret, "liste");
    });
    let survol = null;
    const surligner = s => { if (s !== survol && !E.fiche) { survol = s; Carte.activer(s, false); } };
    $("liste").addEventListener("mouseover", e => { const b = e.target.closest(".pro"); surligner(b ? b.dataset.siret : null); });
    $("liste").addEventListener("mouseleave", () => surligner(null));
    $("bascule").addEventListener("click", () => {
      changerPanneau(panneau === "liste" ? "carte" : "liste");
      if (panneau === "carte") { Carte.recadrer([], E.fiche ? null : calculer().l); if (E.fiche) Carte.activer(E.fiche, true); }
    });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && E.fiche && document.activeElement !== $("quoi")) fermer(); });
    window.addEventListener("hashchange", rendre);
  }

  /* ---- Démarrage ---- */
  async function charger() {
    if (window.DONNEES) return window.DONNEES;
    const lireJson = async u => { const r = await fetch(u); if (!r.ok) throw new Error(u + " : " + r.status); return r.json(); };
    // ?demo=1 : professionnels fictifs, seulement dans le dépôt (ce dossier n'est pas copié à la mise en ligne)
    const dossier = new URLSearchParams(location.search).get("demo") ? "../demo/donnees/" : "donnees/";
    const [annuaire, osm] = await Promise.all([lireJson(dossier + "annuaire.json"), lireJson(dossier + "osm.json").catch(() => ({ fiches: {} }))]);
    return { annuaire, osm };
  }
  function assembler({ annuaire, osm }) {
    D = annuaire;
    const index = l => Object.fromEntries(l.map(x => [x.id || x.code, x]));
    metiers = index(D.metiers); categories = index(D.categories); communes = index(D.communes);
    for (const f of D.fiches) {
      const o = osm.fiches[f.siret] || {}, c = f.contacts || {};
      f.origines = f.metiers;
      f.metiers = Object.keys(f.origines).filter(m => metiers[m]);
      f.icone = metiers[f.metiers[0]].categories[0];
      f.telephone = c.telephone ? c.telephone.valeur : o.telephone;
      f.source_telephone = c.telephone ? c.telephone.source : "OpenStreetMap";
      f.site = c.site ? c.site.valeur : o.site;
      f.source_site = c.site ? c.site.source : "OpenStreetMap";
      f.horaires = o.horaires;
      f.osm = o.osm;
      if (f.certifications && !f.certifications.length) delete f.certifications;
    }
    parSiret = Object.fromEntries(D.fiches.map(f => [f.siret, f]));
  }
  charger().then(d => {
    assembler(d);
    moteur = Recherche.creer(D);
    if (new URLSearchParams(location.search).get("integre")) document.body.classList.add("integre");
    const bandeau = D.demo ? "Démonstration : tous les professionnels affichés sont fictifs." : CONFIG.bandeau;
    if (bandeau) document.body.insertAdjacentHTML("afterbegin", `<p class="bandeau">${esc(bandeau)}</p>`);
    document.querySelectorAll("[data-icone]").forEach(x => { x.innerHTML = icone(x.dataset.icone, 18); });
    $("ou").insertAdjacentHTML("beforeend", D.communes.map(c => `<option value="${c.code}">${esc(c.nom)}</option>`).join(""));
    accueil();
    $("resultats").hidden = false;             // la carte a besoin d'une taille pour se préparer
    Carte.creer(D, { ouvrir: s => ouvrir(s, panneau), nom: activites, legende,
      commune: c => aller({ ou: c, rayon: "0", fiche: "", zone: "" }),
      ensemble: () => {
        const ecrite = !!E.q && moteur.lieu(E.q).communes.length > 0;   // commune écrite dans la recherche
        if (E.ou ? ["moi", "tout"].includes(E.ou) : !ecrite) return false;
        aller({ ou: ecrite ? "tout" : "", vue: "tout", rayon: "", fiche: "", zone: "" });
        return true;
      },
       bouge: () => { if (E.zone && !E.fiche && !sansCarte(E)) resultats(); } });
    brancher();
    $("chargement").hidden = true;
    rendre();
  }).catch(e => { console.error(e); $("chargement").textContent = "L'annuaire n'a pas pu être chargé. Réessayez dans quelques instants."; });
})();
