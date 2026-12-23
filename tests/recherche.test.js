const test = require("node:test"), assert = require("node:assert");
const fs = require("node:fs"), path = require("node:path");
const R = require("../site/js/recherche.js");
const lire = f => fs.readFileSync(path.join(__dirname, "..", f), "utf8").trim().split(/\r?\n/).slice(1).map(l => l.split(";"));
const metiers = lire("referentiel/metiers.csv").map(([id, libelle, c, s]) => ({ id, libelle, categories: c.split("|"), synonymes: s.split("|") }));
const categories = lire("referentiel/categories.csv").map(([id, libelle]) => ({ id, libelle }));
const communes = JSON.parse(fs.readFileSync(path.join(__dirname, "../demo/communes.geojson"), "utf8")).features
  .map(f => ({ code: f.properties.code, nom: f.properties.nom, codes_postaux: f.properties.codesPostaux }));
const fiches = metiers.map((m, i) => ({ siret: String(i), nom: "Exemple " + i, metiers: [m.id] }))
  .concat([{ siret: "martin", nom: "Boulangerie Martin", metiers: ["boulanger"] }, { siret: "vive", nom: "L'Eau Vive", metiers: ["fleuriste"] },
    { siret: "ferme", nom: "La Ferme fictive", metiers: ["producteur"], certifications: [{ type: "Agriculture biologique" }] }]);
const m = R.creer({ metiers, categories, communes, fiches });
const code = nom => communes.find(c => c.nom === nom).code;

test("un besoin écrit en langage courant mène au bon métier", () => {
  for (const [q, metier] of [["fuite d'eau", "plombier"], ["Je cherche un coiffeur", "coiffeur"], ["réparer mon vélo", "velo"], ["porte claquée", "serrurier"],
    ["taille de haie", "paysagiste"], ["panneaux solaires", "photovoltaique"], ["machine à laver en panne", "reparation_electromenager"], ["permis de conduire", "auto_ecole"], ["femme de ménage", "menage"]])
    assert.strictEqual(m.chercher(q).metiers[0], metier, q);
});
test("les fautes de frappe courantes sont acceptées", () => {
  for (const [q, metier] of [["plonbier", "plombier"], ["coifeur", "coiffeur"], ["électrisien", "electricien"], ["charpantier", "charpentier"]])
    assert.strictEqual(m.chercher(q).metiers[0], metier, q);
});
test("la commune est reconnue, même abrégée ou mal écrite", () => {
  assert.deepStrictEqual(m.lieu("plombier à Dives").communes, [code("Dives-sur-Mer")]);
  assert.deepStrictEqual(m.lieu("coiffeur Houlgatte").communes, [code("Houlgate")]);
  assert.deepStrictEqual(m.lieu("Merville Franceville").communes, [code("Merville-Franceville-Plage")]);
  assert.strictEqual(m.lieu("boucher Gonneville").communes.length, 2);
  assert.ok(m.lieu("boulangerie 14160").communes.includes(code("Dives-sur-Mer")));
  assert.deepStrictEqual(m.lieu("pharmacie").communes, []);
});
test("« près de moi » demande la position", () => {
  assert.strictEqual(m.lieu("garage près de chez moi").pres, true);
  assert.strictEqual(m.chercher("garage près de moi").metiers[0], "garagiste");
});
test("un nom précis passe devant le métier", () => assert.deepStrictEqual([...m.chercher("boulangerie martin").scores.keys()], ["martin"]));
test("un mot commun dans un nom ne parasite pas la recherche", () => assert.ok(!m.chercher("fuite d'eau").scores.has("vive")));
test("les labels se cherchent aussi", () => assert.deepStrictEqual([...m.chercher("bio").scores.keys()], ["ferme"]));
test("un mot inconnu ne donne rien", () => assert.strictEqual(m.chercher("xyzzyx").scores.size, 0));
test("horaires en français, ou rien s'ils sont trop complexes", () => {
  assert.deepStrictEqual(R.horaires("Mo-Fr 09:00-12:00,14:00-18:30; Su off"), ["Lundi au vendredi : 9 h – 12 h et 14 h – 18 h 30", "Dimanche : fermé"]);
  assert.strictEqual(R.horaires("Mo-Fr sunrise-sunset"), null);
});
