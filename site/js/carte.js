/* La carte : épingles pour les adresses publiées, étiquettes de commune pour les professionnels dont l'adresse n'est pas publiée. */
const Carte = (() => {
  "use strict";
  const IGN = (couche, format) => "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=" + couche +
    "&STYLE=normal&FORMAT=image%2F" + format + "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}";
  let carte, amas, secteurs, vous, emprise, ouvrir, noms;
  const marqueurs = new Map(), etiquettes = new Map();
  let actif = null;

  function webgl() {
    try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; }
  }

  function creer(donnees, options) {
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
    const contours = L.geoJSON(donnees.communes.map(c => ({ type: "Feature", properties: {}, geometry: c.contour })),
      { interactive: false, style: { color: "#59623a", weight: 1, opacity: .55, fillColor: "#B1B993", fillOpacity: .1 } }).addTo(carte);
    emprise = contours.getBounds();
    carte.fitBounds(emprise);
    plan.addTo(carte);
    L.control.layers({ "Plan": plan, "Vue aérienne": satellite }, null, { position: "topright" }).addTo(carte);
    amas = L.markerClusterGroup({
      showCoverageOnHover: false, maxClusterRadius: 46, chunkedLoading: true,
      iconCreateFunction: g => L.divIcon({ className: "", iconSize: [40, 40], html: `<div class="amas">${g.getChildCount()}</div>` }),
    }).addTo(carte);
    secteurs = L.layerGroup().addTo(carte);
    // De loin, seules les quantités sont écrites : les noms de communes se chevaucheraient.
    const lisible = () => $carte.classList.toggle("loin", carte.getZoom() < 12);
    carte.on("zoomend", lisible); lisible();
    carte.on("moveend", () => options.bouge());
    new ResizeObserver(() => carte.invalidateSize({ pan: false })).observe($carte);
  }

  const epingle = (f, on) => L.divIcon({ className: "", iconSize: [34, 34], iconAnchor: [17, 40],
    html: `<div class="epingle${on ? " actif" : ""}">${icone(f.icone, 17)}</div>` });
  const etiquette = (g, on) => L.divIcon({ className: "", iconSize: [0, 0],
    html: `<div class="secteur${on ? " actif" : ""}"><b>${g.fiches.length}</b><span>${esc(g.fiches[0].commune)}</span></div>` });

  function montrer(fiches, cadrer) {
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
    if (cadrer) recadrer(fiches);
  }

  function bulle(g) {
    const d = document.createElement("div");
    d.innerHTML = `<p><strong>${esc(g.fiches[0].commune)}</strong><br>${g.fiches.length > 1 ? g.fiches.length + " professionnels" : "1 professionnel"} dont l'adresse n'est pas affichée :</p>
      <ul class="bulle">${g.fiches.map(f => `<li><button type="button" data-siret="${esc(f.siret)}">${esc(f.nom)}<small>${esc(noms(f))}</small></button></li>`).join("")}</ul>`;
    d.addEventListener("click", e => { const b = e.target.closest("[data-siret]"); if (b) { carte.closePopup(); ouvrir(b.dataset.siret); } });
    return d;
  }

  function recadrer(fiches) {
    carte.invalidateSize({ pan: false });
    if (!carte.getSize().x) return;
    const b = fiches.length ? L.latLngBounds(fiches.map(f => [f.lat, f.lon])) : emprise;
    carte.fitBounds(b, { padding: [50, 50], maxZoom: 14, animate: false });
  }

  /* Met en avant une fiche ; deplacer : amène la carte dessus. */
  function activer(siret, deplacer) {
    if (actif) {
      const m = marqueurs.get(actif), g = etiquettes.get(actif);
      if (m) m.m.setIcon(epingle(m.f)); else if (g) g.m.setIcon(etiquette(g));
    }
    actif = siret;
    const m = marqueurs.get(siret), g = etiquettes.get(siret);
    if (m) {
      const parent = amas.getVisibleParent(m.m);
      m.m.setIcon(epingle(m.f, true));
      if (deplacer) {
        if (parent !== m.m || carte.getZoom() < 14) carte.setView([m.f.lat, m.f.lon], Math.max(16, carte.getZoom()), { animate: false });
        else if (!carte.getBounds().pad(-.1).contains(m.m.getLatLng())) carte.panTo(m.m.getLatLng());
      }
    } else if (g) {
      g.m.setIcon(etiquette(g, true));
      if (deplacer && !carte.getBounds().pad(-.1).contains(g.m.getLatLng())) carte.panTo(g.m.getLatLng());
    }
  }

  function position(p) {
    if (vous) { vous.remove(); vous = null; }
    if (p) vous = L.marker([p.lat, p.lon], { icon: L.divIcon({ className: "", iconSize: [18, 18], html: '<div class="vous"></div>' }), title: "Vous êtes ici", interactive: false }).addTo(carte);
  }

  const contient = f => carte.getBounds().contains([f.lat, f.lon]);
  return { creer, montrer, activer, position, recadrer, contient, taille: () => carte.invalidateSize({ pan: false }) };
})();
