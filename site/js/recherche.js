/* Recherche en langage courant : « fuite d'eau à Dives », « réparer mon vélo près de moi », « garage martin ».
   Aucun affichage ici, pour pouvoir tester ce fichier seul (tests/recherche.test.js). */
(function (racineGlobale) {
  "use strict";
  const VIDES = new Set(("a au aux de du des d l le la les un une et ou en dans sur pour par avec chez je j ai mon ma mes me m moi " +
    "nous notre nos cherche chercher recherche trouver trouve besoin veux voudrais faire qui que quel quelle est il elle s se son sa ses " +
    "professionnel professionnels pro artisan artisans entreprise entreprises garde panne bon bonne pas cher urgent urgence vers plus proche").split(" "));
  const PRES = /\b(pres|autour|proche|a cote|a proximite)( de)?( chez)? (moi|ma position)\b|\ba proximite\b/;
  const FINS = ["ateurs", "ateur", "ations", "ation", "isserie", "issier", "erie", "ement", "euses", "euse", "eurs", "eur", "iers", "ier",
    "iere", "agiste", "istes", "iste", "ages", "age", "ure", "er", "ee", "es", "e", "s", "x"];

  const normaliser = t => String(t || "").toLowerCase().replace(/œ/g, "oe").replace(/æ/g, "ae")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

  /* Ramène « plombier » et « plomberie » à « plomb » : la partie commune fait au moins 5 lettres (sinon on n'enlève que la fin légère). */
  function racine(mot) {
    for (const f of FINS) if (mot.endsWith(f) && mot.length - f.length >= (f.length > 2 ? 5 : 4)) return mot.slice(0, -f.length);
    return mot;
  }
  const mots = t => normaliser(t).split(" ").filter(m => m && !VIDES.has(m) && (m.length > 1 || /\d/.test(m)));
  const racines = t => mots(t).map(racine);

  /* Nombre de fautes entre deux mots (lettres changées, ajoutées, oubliées ou inversées), arrêté à max + 1. */
  function fautes(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    let av = [], pr = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const li = [i];
      for (let j = 1; j <= b.length; j++) {
        li[j] = Math.min(pr[j] + 1, li[j - 1] + 1, pr[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) li[j] = Math.min(li[j], av[j - 2] + 1);
      }
      if (Math.min(...li) > max) return max + 1;
      av = pr; pr = li;
    }
    return pr[b.length];
  }
  const tolerance = m => m.length >= 8 ? 2 : m.length >= 5 ? 1 : 0;

  /* Façons courantes d'écrire une commune : nom complet, ou début du nom (« Dives », « Merville »). */
  function aliasCommunes(communes) {
    const alias = new Map(), ajouter = (a, code) => alias.set(a, (alias.get(a) || new Set()).add(code));
    for (const c of communes) {
      const n = normaliser(c.nom), m = n.split(" ");
      ajouter(n, c.code);
      if (m[0] === "saint") ajouter(n.replace("saint", "st"), c.code);
      const court = n.replace(/ (sur mer|en auge|les monts|plage)$/, "");
      if (court !== n) ajouter(court, c.code);
      if (m[0] !== "saint" && court.includes(" ")) court.split(" ").forEach(x => ajouter(x, c.code));
    }
    return alias;
  }

  function creer(donnees) {
    const alias = aliasCommunes(donnees.communes);
    const parCP = new Map();
    for (const c of donnees.communes) for (const cp of c.codes_postaux || []) parCP.set(cp, (parCP.get(cp) || new Set()).add(c.code));
    const metiers = donnees.metiers.map(m => ({ id: m.id, mots: new Set(racines([m.libelle, ...m.synonymes].join(" "))),
      bruts: [...new Set(mots([m.libelle, ...m.synonymes].join(" ")))] }));
    for (const m of donnees.metiers) for (const c of m.categories) {
      const cat = donnees.categories.find(x => x.id === c);
      if (cat && m.categories.length === 1) metiers.find(x => x.id === m.id).cat = new Set(racines(cat.libelle));
    }
    const fiches = donnees.fiches.map(f => {
      const t = [f.nom, ...(f.certifications || []).map(c => c.type)].join(" ");      // « bio » ou « RGE » se cherchent aussi
      return { f, mots: racines(t), bruts: mots(t) };
    });
    const vocabulaire = new Set(metiers.flatMap(m => [...m.mots]));

    /* Sépare le lieu du reste de la phrase. */
    function lieu(texte) {
      let t = " " + normaliser(texte) + " ", codes = null, pres = false;
      if (PRES.test(t)) { pres = true; t = t.replace(PRES, " "); }
      const cp = t.match(/ (\d{5}) /);
      if (cp && parCP.has(cp[1])) { codes = parCP.get(cp[1]); t = t.replace(cp[0], " "); }
      const noms = [...alias.keys()].sort((a, b) => b.length - a.length);
      for (const a of noms) if (t.includes(" " + a + " ")) { codes = alias.get(a); t = t.replace(" " + a + " ", " "); break; }
      if (!codes) for (const m of t.trim().split(" ")) {
        if (m.length < 5 || vocabulaire.has(racine(m))) continue;
        const a = noms.find(x => !x.includes(" ") && x[0] === m[0] && fautes(m, x, 1) <= 1);
        if (a) { codes = alias.get(a); t = t.replace(" " + m + " ", " "); break; }
      }
      return { reste: t.trim(), communes: codes ? [...codes] : [], pres };
    }

    /* 1 : même mot ; 0,8 ou 0,6 : début du mot (saisie en cours) ; 0,5 : faute de frappe. */
    function qualites(q, listes, ensemble) {
      const res = new Map();
      listes.forEach((l, i) => { if (ensemble(l).includes(q)) res.set(i, 1); });
      if (q.length >= 3) listes.forEach((l, i) => { if (!res.has(i) && ensemble(l).some(m => m.startsWith(q))) res.set(i, 0.6); });
      return res;
    }
    function qualitesFloues(q, listes) {
      const res = new Map(), max = tolerance(q);
      if (max) listes.forEach((l, i) => { if (l.bruts.some(m => m[0] === q[0] && fautes(q, m, max) <= max)) res.set(i, 0.5); });
      return res;
    }

    function chercher(texte) {
      const l = lieu(texte), bruts = new Map(mots(l.reste).map(m => [racine(m), m])), qs = [...bruts.keys()];
      if (!qs.length) return { ...l, vide: true, metiers: [], scores: null };
      const sm = metiers.map(() => 0), sf = fiches.map(() => 0);
      const position = new Map(metiers.map((m, i) => [m.id, i]));
      for (const q of qs) {
        const em = m => [...m.mots], ef = f => f.mots;
        let qm = qualites(q, metiers, em), qf = qualites(q, fiches, ef);
        if (!qm.size) metiers.forEach((m, i) => { if (m.cat && m.cat.has(q)) qm.set(i, 0.7); });
        if (!qm.size && !qf.size) { qm = qualitesFloues(bruts.get(q), metiers); if (!qm.size) qf = qualitesFloues(bruts.get(q), fiches); }
        const notes = fiches.map((x, i) => Math.max(0.95 * (qf.get(i) || 0), ...x.f.metiers.map(m => qm.get(position.get(m)) || 0)));
        const nb = notes.filter(Boolean).length;
        const poids = Math.log(1 + fiches.length / Math.max(nb, 1));
        notes.forEach((n, i) => { sf[i] += n * poids; });
        qm.forEach((n, i) => { sm[i] += n * Math.log(1 + metiers.length / qm.size); });
      }
      const mm = Math.max(0, ...sm), mf = Math.max(0, ...sf);
      const scores = new Map();
      if (mf) sf.forEach((s, i) => { if (s >= 0.65 * mf) scores.set(fiches[i].f.siret, s); });
      const reconnus = metiers.map((m, i) => [m.id, sm[i]]).filter(x => mm && x[1] >= 0.65 * mm).sort((a, b) => b[1] - a[1]).map(x => x[0]);
      return { ...l, vide: false, metiers: reconnus, scores };
    }

    /* Propositions pendant la saisie : métiers, communes, puis noms. */
    function proposer(texte) {
      const l = lieu(texte), n = normaliser(texte);
      if (n.length < 2) return [];
      const r = chercher(texte), res = [];
      r.metiers.slice(0, 4).forEach(id => res.push({ type: "metier", id, communes: l.communes }));
      donnees.communes.filter(c => normaliser(c.nom).startsWith(n)).slice(0, 3).forEach(c => res.push({ type: "commune", id: c.code }));
      const q = racines(l.reste);
      if (q.length) fiches.filter(x => q.every(m => x.mots.some(y => y.startsWith(m)))).slice(0, 4)
        .forEach(x => res.push({ type: "fiche", id: x.f.siret }));
      return res;
    }
    return { chercher, proposer, lieu };
  }

  /* Distance à vol d'oiseau, en kilomètres. */
  function distance(a, b) {
    const r = Math.PI / 180, x = (b.lon - a.lon) * r * Math.cos((a.lat + b.lat) / 2 * r), y = (b.lat - a.lat) * r;
    return Math.sqrt(x * x + y * y) * 6371;
  }

  /* Horaires d'OpenStreetMap (« Mo-Sa 09:00-19:00 ; PH off ») en français. Une écriture trop complexe n'est pas interprétée. */
  function horaires(texte) {
    const J = { Mo: "lundi", Tu: "mardi", We: "mercredi", Th: "jeudi", Fr: "vendredi", Sa: "samedi", Su: "dimanche", PH: "jours fériés" };
    if (/^24\/7$/.test(texte.trim())) return ["Tous les jours, 24 h sur 24"];
    const jour = "(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)", plage = "\\d{1,2}:\\d{2}-\\d{1,2}:\\d{2}";
    const forme = new RegExp(`^(?:(${jour}(?:-${jour})?(?:,\\s*${jour}(?:-${jour})?)*)\\s+)?(off|closed|${plage}(?:,\\s*${plage})*)$`);
    const res = [];
    for (const p of texte.split(";").map(x => x.trim()).filter(Boolean)) {
      const m = p.match(forme);
      if (!m) return null;
      const jours = m[1] ? m[1].split(/,\s*/).map(x => x.split("-").map(y => J[y]).join(" au ")).join(", ") : "tous les jours";
      const heures = /off|closed/.test(m[2]) ? "fermé" : m[2].split(/,\s*/).map(x => x.replace(/(\d{1,2}):(\d{2})/g, (_, h, mn) => +h + " h" + (mn === "00" ? "" : " " + mn)).replace("-", " – ")).join(" et ");
      res.push(jours[0].toUpperCase() + jours.slice(1) + " : " + heures);
    }
    return res.length ? res : null;
  }

  const api = { creer, normaliser, racine, fautes, distance, horaires };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else racineGlobale.Recherche = api;
})(typeof window !== "undefined" ? window : globalThis);
