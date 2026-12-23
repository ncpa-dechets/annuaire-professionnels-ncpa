/* Parcours complet dans un vrai navigateur, sur ordinateur et sur téléphone. N'écrit que des comptages, jamais de nom.
   node tests/navigateur.js [adresse] ; demande playwright-core et Chrome. */
const { chromium } = require("playwright-core");
const assert = require("node:assert");
const path = require("node:path");
const adresse = process.argv[2] || "file://" + path.join(__dirname, "..", "essai.html");

(async () => {
  const nav = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : { channel: "chrome" });
  for (const [nom, options] of [["ordinateur", { viewport: { width: 1360, height: 820 } }], ["téléphone", { viewport: { width: 390, height: 800 }, isMobile: true, hasTouch: true }]]) {
    const c = await nav.newContext({ ...options, permissions: ["geolocation"], geolocation: { latitude: 49.2867, longitude: -0.0993 } });
    const p = await c.newPage(), erreurs = [];
    let fond = 0;
    p.on("pageerror", e => erreurs.push(e.message));
    p.on("response", r => { if (/openfreemap|geopf/.test(r.url()) && r.ok()) fond++; });
    const mobile = nom === "téléphone";
    const compte = () => p.textContent("#compte");
    await p.goto(adresse);
    await p.waitForSelector("#chargement", { state: "hidden" });
    assert.strictEqual(await p.locator(".categorie").count(), 10);
    await p.locator(".categorie").first().click();
    // page du domaine : ses métiers avant la carte, avec les mêmes nombres que la liste
    await p.waitForSelector("#domaine .besoins a");
    assert.ok(await p.locator("#resultats").isHidden(), "la carte attend le choix d'un métier");
    const annonce = parseInt(await p.locator(".besoins .nb").first().textContent(), 10);
    await p.locator(".besoins a").first().click();
    await p.waitForSelector(".pro");
    assert.strictEqual(parseInt(await compte(), 10), annonce);
    await p.locator("#vers-domaine").click();
    await p.selectOption("#ou", "14225");
    await p.waitForFunction(() => /Dives-sur-Mer/.test(document.querySelector("#domaine [role=status]").textContent));
    await p.selectOption("#ou", "");
    await p.waitForFunction(() => /territoire/.test(document.querySelector("#domaine [role=status]").textContent));
    await p.locator(".tete-domaine .principal").click();
    await p.waitForSelector(".pro");
    console.log(nom, "| Habitat :", await compte());
    await p.locator(".puce").first().click();
    await p.waitForSelector('.puce[aria-pressed="true"]');
    // recherche en langage courant
    await p.fill("#quoi", "fuite d'eau à Dives");
    await p.keyboard.press("Enter");
    await p.waitForFunction(() => /Plombier/.test(document.getElementById("compris").textContent));
    assert.strictEqual(await p.locator("#ou option:checked").textContent(), "Dives-sur-Mer");
    console.log(nom, "| fuite d'eau à Dives :", await compte());
    // fiche, puis retour au même endroit
    await p.locator(".pro").first().click();
    await p.waitForSelector("#fiche h1");
    assert.ok(await p.locator("#liste-vue").isHidden(), "la fiche remplace la liste");
    await p.locator("#fermer").click();
    await p.waitForSelector("#liste-vue");
    // proximité
    await p.selectOption("#ou", "moi");
    await p.waitForSelector(".km");
    console.log(nom, "| autour de moi :", await compte());
    // carte
    if (mobile) await p.locator("#bascule").click();
    await p.waitForSelector("#carte .epingle, #carte .amas, #carte .secteur");
    await p.waitForTimeout(2500);
    assert.ok(!(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)), "débordement horizontal");
    // vue d'ensemble : communes colorées ; un clic zoome et filtre la liste, le bouton ramène à l'ensemble
    await p.goto(adresse + "#cat=habitat");
    await p.reload();
    await p.waitForSelector("#chargement", { state: "hidden" });
    const total = await compte();
    if (mobile) await p.locator("#bascule").click();
    assert.ok(await p.locator(".nombre").count() > 1, "communes chiffrées");
    assert.strictEqual(await p.locator("#carte .epingle, #carte .amas, #carte .secteur").count(), 0);
    await p.locator(".nombre").first().dispatchEvent("click");
    await p.waitForSelector(".vue-ensemble");
    assert.match(p.url(), /ou=\d{5}/);
    assert.notStrictEqual(await compte(), total);
    await p.locator(".vue-ensemble").click();
    await p.waitForSelector(".nombre");
    assert.strictEqual(await compte(), total);
    // le même bouton quitte aussi une commune écrite dans la recherche
    await p.goto(adresse + "#q=plombier%20%C3%A0%20Dives");
    await p.reload();
    await p.waitForSelector("#chargement", { state: "hidden" });
    if (mobile) await p.locator("#bascule").click();
    await p.locator(".vue-ensemble").click();
    await p.waitForSelector(".nombre");
    assert.ok(await p.locator(".nombre").count() > 1, "retour à tout le territoire");
    // étiquette d'une commune, puis fiche dans la bulle
    await p.goto(adresse + "#cat=habitat&ou=14225&rayon=0");
    await p.reload();
    await p.waitForSelector("#chargement", { state: "hidden" });
    if (mobile) await p.locator("#bascule").click();
    await p.locator(".secteur").first().dispatchEvent("click");
    await p.locator(".bulle button").first().click();
    await p.waitForSelector("#fiche h1");
    assert.ok(await p.locator("#fiche").isVisible());
    assert.deepStrictEqual(erreurs, []);
    console.log(nom, "| fond de carte :", fond ? "chargé" : "NON CHARGÉ (réseau ?)");
    await c.close();
  }
  await nav.close();
  console.log("Parcours réussi");
})().catch(e => { console.error(e.message.split("\n")[0]); process.exit(1); });
