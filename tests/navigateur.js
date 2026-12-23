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
    await p.locator(".categorie h2 a").first().click();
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
    // clic sur une étiquette de commune, puis sur une fiche de la bulle
    await p.goto(adresse + "#cat=habitat&metier=electricien");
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
