/* La carte a deux vues :
   - de loin, chaque commune est colorée selon le nombre de professionnels trouvés ;
   - de près, une épingle par adresse publiée et une étiquette par commune pour ceux dont l'adresse n'est pas affichée. */
const Carte = (() => {
  "use strict";
  const IGN = (couche, format) => "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=" + couche +
    "&STYLE=normal&FORMAT=image%2F" + format + "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}";
  const SEUIL = 12;                                   // niveau de zoom où l'on passe d'une vue à l'autre
  const TEINTES = ["#dfe4cb", "#c3cba3", "#9da877", "#75814f", "#4c5631"];
  let carte, amas, secteurs, vous, emprise, ouvrir, noms, options, contours, nombres, retour, communeActive = "", classes = [], comptes = new Map();
  const zones = new Map();
  const marqueurs = new Map(), etiquettes = new Map();
  let actif = null;

  function webgl() {
    try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; }
  }

  function creer(donnees, opt) {
    options = opt;
    const $carte = document.getElementById("carte");
    ouvrir = options.ouvrir;
    noms = options.nom;
    carte = L.map("carte", { zoomControl: false, maxZoom: 19, minZoom: 9, zoomSnap: .25, zoomDelta: 1, wheelPxPerZoomLevel: 90 });
    L.control.zoom({ position: "topright", zoomInTitle: "Zoomer", zoomOutTitle: "Dézoomer" }).addTo(carte);
    L.control.scale({ imperial: false, position: "bottomright" }).addTo(carte);
    carte.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
    // Le fond clair demande WebGL (dessin accéléré) ; sinon, on se replie sur le plan de l'IGN.
    const plan = webgl()
      ? L.maplibreGL({ style: "https://tiles.openfreemap.org/styles/positron", attribution: '&copy; <a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">contributeurs OpenStreetMap</a>' })
      : L.tileLayer(IGN("GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "png"), { maxNativeZoom: 19, maxZoom: 19, attribution: "© IGN / Géoplateforme" });
    const satellite = L.tileLayer(IGN("ORTHOIMAGERY.ORTHOPHOTOS", "jpeg"), { maxNativeZoom: 19, maxZoom: 19, attribution: "© IGN / Géoplateforme" });
    contours = L.geoJSON(donnees.communes.map(c => ({ type: "Feature", properties: { code: c.code, nom: c.nom, lat: c.lat, lon: c.lon }, geometry: c.contour })), {
      onEachFeature: (f, zone) => {
        zones.set(f.properties.code, zone);
        zone.bindTooltip(() => infobulle(f.properties), { sticky: true, direction: "top", className: "nom-commune" });
        zone.on({ click: () => choisir(f.properties.code), mouseover: () => { if (deLoin() && comptes.get(f.properties.code)) zone.setStyle({ weight: 3 }).bringToFront(); }, mouseout: () => peindre() });
      },
    }).addTo(carte);
    emprise = contours.getBounds();
    carte.fitBounds(emprise);
    plan.addTo(carte);
    L.control.layers({ "Plan": plan, "Vue aérienne": satellite }, null, { position: "topright" }).addTo(carte);
    amas = L.markerClusterGroup({
      showCoverageOnHover: false, maxClusterRadius: 46, chunkedLoading: true,
      iconCreateFunction: g => L.divIcon({ className: "", iconSize: [40, 40], html: `<div class="amas">${g.getChildCount()}</div>` }),
    });
    secteurs = L.layerGroup();
    nombres = L.layerGroup();
    retour = L.control({ position: "topleft" });
    retour.onAdd = () => {
      // Si la recherche porte sur une commune, « ensemble » la relance sur tout le territoire, et la carte se recadre avec les nouveaux chiffres.
      const b = L.DomUtil.create("button", "vue-ensemble");
      b.type = "button";
      b.innerHTML = icone("retour", 16) + "Toutes les communes";
      L.DomEvent.disableClickPropagation(b);
      b.addEventListener("click", () => { if (!options.ensemble()) recadrer([]); });
      return b;
    };
    carte.on("zoomend", vue);
    vue();
    carte.on("moveend", () => options.bouge());
    new ResizeObserver(() => carte.invalidateSize({ pan: false })).observe($carte);
  }

  const deLoin = () => carte.getZoom() < SEUIL;
  const infobulle = c => { const n = comptes.get(c.code) || 0; return `<strong>${esc(c.nom)}</strong><br>${n ? n + (n > 1 ? " professionnels" : " professionnel") : "Aucun professionnel trouvé"}`; };

  function choisir(code) {
    if (!deLoin() || !comptes.get(code)) return;
    zones.get(code).closeTooltip();
    options.commune(code);
  }

  /* Cinq classes au plus, recalculées pour chaque recherche ; elles s'élargissent vers le haut pour que les plus grandes communes se distinguent. */
  function classer() {
    const v = [...comptes.values()], max = Math.max(0, ...v), n = TEINTES.length;
    classes = [];
    let bas = 1;
    TEINTES.forEach((teinte, i) => {
      const haut = Math.round(max * ((i + 1) / n) ** 2);
      if (haut < bas) return;
      if (v.some(x => x >= bas && x <= haut)) classes.push({ min: bas, max: haut, teinte, fonce: i > 3 });
      bas = haut + 1;
    });
  }
  const classe = code => classes.find(c => comptes.get(code) >= c.min && comptes.get(code) <= c.max);

  function peindre() {
    const loin = deLoin();
    zones.forEach((zone, code) => {
      const c = classe(code), on = code === communeActive;
      zone.setStyle({ color: on ? "#23241f" : "#59623a", weight: on ? 3 : loin ? 1 : 1.2, opacity: on ? 1 : .7, fillColor: c ? c.teinte : "#fff", fillOpacity: loin ? (c ? .82 : .35) : 0 });
      if (zone.getElement()) zone.getElement().style.cursor = loin && c ? "pointer" : "";
    });
    if (communeActive && zones.has(communeActive)) zones.get(communeActive).bringToFront();
  }

  /* Affiche les couches de la vue courante, et la légende qui va avec. */
  function vue() {
    const loin = deLoin();
    for (const [couche, visible] of [[amas, !loin], [secteurs, !loin], [nombres, loin]])
      if (visible !== carte.hasLayer(couche)) { if (visible) couche.addTo(carte); else couche.remove(); }
    if (loin) retour.remove(); else if (!retour._map) retour.addTo(carte);
    zones.forEach(z => { if (loin) z.getTooltip().options.interactive = false; else z.closeTooltip(); z.getTooltip().setOpacity(loin ? .95 : 0); });
    // Le nom n'est écrit que s'il tient dans la commune ; sinon, il apparaît au survol.
    nombres.eachLayer(m => {
      const b = zones.get(m.code).getBounds(), large = carte.latLngToLayerPoint(b.getNorthEast()).x - carte.latLngToLayerPoint(b.getSouthWest()).x;
      if (m.getElement()) m.getElement().classList.toggle("nomme", carte.getSize().x >= 600 && large * .85 > zones.get(m.code).feature.properties.nom.length * 6.5);
    });
    peindre();
    options.legende(loin ? classes : null);
  }

  const epingle = (f, on) => L.divIcon({ className: "", iconSize: [34, 34], iconAnchor: [17, 40],
    html: `<div class="epingle${on ? " actif" : ""}">${icone(f.icone, 17)}</div>` });
  const etiquette = (g, on) => L.divIcon({ className: "", iconSize: [0, 0],
    html: `<div class="secteur${on ? " actif" : ""}"><b>${g.fiches.length}</b><span>${esc(g.fiches[0].commune)}</span></div>` });

  function montrer(fiches, cadrer, lieu) {
    comptes = new Map();
    fiches.forEach(f => comptes.set(f.code_commune, (comptes.get(f.code_commune) || 0) + 1));
    classer();
    nombres.clearLayers();
    zones.forEach((zone, code) => {
      const c = classe(code), p = zone.feature.properties;
      if (!c) return;
      const m = L.marker([p.lat, p.lon], { alt: `${p.nom} : ${comptes.get(code)}`, icon: L.divIcon({ className: "", iconSize: [0, 0],
        html: `<div class="nombre${c.fonce ? " clair" : ""}">${comptes.get(code)}<span>${esc(p.nom)}</span></div>` }) }).on("click", () => choisir(code));
      m.code = code;
      nombres.addLayer(m);
    });
    amas.clearLayers(); secteurs.clearLayers(); marqueurs.clear(); etiquettes.clear(); actif = null;
    const groupes = new Map();
    for (const f of fiches) {
      if (f.position === "adresse") {
        const m = L.marker([f.lat, f.lon], { icon: epingle(f), title: f.nom, alt: f.nom });
        m.on("click", () => ouvrir(f.siret));
        marqueurs.set(f.siret, { m, f });
      } else {
        if (!groupes.has(f.code_commune)) groupes.set(f.code_commune, { fiches: [], lat: f.lat, lon: f.lon });
        groupes.get(f.code_commune).fiches.push(f);
      }
    }
    amas.addLayers([...marqueurs.values()].map(x => x.m));
    for (const g of groupes.values()) {
      g.m = L.marker([g.lat, g.lon], { icon: etiquette(g), zIndexOffset: 500, title: `${g.fiches[0].commune} : ${g.fiches.length} sans adresse affichée`, alt: `${g.fiches.length} sans adresse publiée à ${g.fiches[0].commune}` });
      g.m.bindPopup(() => bulle(g), { minWidth: 230, maxWidth: 280 });
      secteurs.addLayer(g.m);
      g.fiches.forEach(f => etiquettes.set(f.siret, g));
    }
    communeActive = lieu && lieu.codes && lieu.codes.length === 1 ? lieu.codes[0] : "";
    if (cadrer) recadrer(fiches, lieu);
    vue();
  }

  function bulle(g) {
    const d = document.createElement("div");
    d.innerHTML = `<p><strong>${esc(g.fiches[0].commune)}</strong><br>${g.fiches.length > 1 ? g.fiches.length + " professionnels" : "1 professionnel"} dont l'adresse n'est pas affichée :</p>
      <ul class="bulle">${g.fiches.map(f => `<li><button type="button" data-siret="${esc(f.siret)}">${esc(f.nom)}<small>${esc(noms(f))}</small></button></li>`).join("")}</ul>`;
    d.addEventListener("click", e => { const b = e.target.closest("[data-siret]"); if (b) { carte.closePopup(); ouvrir(b.dataset.siret); } });
    return d;
  }

  function recadrer(fiches, lieu) {
    carte.invalidateSize({ pan: false });
    if (!carte.getSize().x) return;
    if (lieu && lieu.moi) return carte.setView([lieu.point.lat, lieu.point.lon], 13, { animate: false });
    if (lieu && lieu.codes && lieu.codes.length) {
      const b = lieu.codes.reduce((e, c) => e.extend(zones.get(c).getBounds()), L.latLngBounds([]));
      carte.fitBounds(b, { padding: [30, 30], animate: false });
      if (lieu.codes.length === 1 && deLoin()) carte.setZoom(SEUIL, { animate: false });
      return;
    }
    const etroit = carte.getSize().x < 600;          // sur téléphone, la légende occupe le bas de la carte
    carte.fitBounds(emprise, { paddingTopLeft: [6, 6], paddingBottomRight: [6, etroit ? 170 : 6], animate: false });
  }

  /* Met en avant une fiche ; deplacer : amène la carte dessus. */
  function activer(siret, deplacer) {
    if (actif) {
      const m = marqueurs.get(actif), g = etiquettes.get(actif);
      if (m) m.m.setIcon(epingle(m.f)); else if (g) g.m.setIcon(etiquette(g));
    }
    if (actif || siret) peindre();
    actif = siret;
    const m = marqueurs.get(siret), g = etiquettes.get(siret);
    const code = m ? m.f.code_commune : g ? g.fiches[0].code_commune : "";
    if (code && deLoin() && !deplacer) return void zones.get(code).setStyle({ weight: 3, color: "#B91E27", opacity: 1 }).bringToFront();
    if (m) {
      const parent = deLoin() ? null : amas.getVisibleParent(m.m);
      m.m.setIcon(epingle(m.f, true));
      if (deplacer) {
        if (parent !== m.m || carte.getZoom() < 14) carte.setView([m.f.lat, m.f.lon], Math.max(16, carte.getZoom()), { animate: false });
        else if (!carte.getBounds().pad(-.1).contains(m.m.getLatLng())) carte.panTo(m.m.getLatLng());
      }
    } else if (g) {
      g.m.setIcon(etiquette(g, true));
      if (deplacer && deLoin()) recadrer([], { codes: [code] });
      else if (deplacer && !carte.getBounds().pad(-.1).contains(g.m.getLatLng())) carte.panTo(g.m.getLatLng());
    }
  }

  function position(p) {
    if (vous) { vous.remove(); vous = null; }
    if (p) vous = L.marker([p.lat, p.lon], { icon: L.divIcon({ className: "", iconSize: [18, 18], html: '<div class="vous"></div>' }), title: "Vous êtes ici", interactive: false }).addTo(carte);
  }

  const contient = f => carte.getBounds().contains([f.lat, f.lon]);
  return { creer, montrer, activer, position, recadrer, contient, taille: () => carte.invalidateSize({ pan: false }) };
})();
