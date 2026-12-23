/* node --test, sans rien installer : un faux R2 en mémoire remplace Cloudflare. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { creer, ENVOIS_PAR_JOUR, MORCEAU, TAILLES, VIDEOS_PAR_JOUR } from "../src/app.js";

const JETON = "a".repeat(32);
const AUTRE = "b".repeat(32);
const PID = "abc123def456";
const CLE = "k".repeat(40);
const lire = (chemin) => readFileSync(new URL(chemin, import.meta.url), "utf8");
const groupes = JSON.parse(lire("../../../data/phrases_famille.json"));
const app = creer({ page: lire("../src/page.html"), icone: new Uint8Array(1), groupes });
const empreinte = (t) => createHash("sha256").update(t).digest("hex");

class FauxR2 {
  objets = new Map();
  suivis = new Map();
  async put(cle, corps, options = {}) {
    const octets = new Uint8Array(await new Response(corps).arrayBuffer());
    this.objets.set(cle, { key: cle, size: octets.length, octets, httpMetadata: options.httpMetadata, customMetadata: options.customMetadata || {} });
  }
  async createMultipartUpload(cle, options) {
    this.suivis.set(cle + "|s1", { options, parties: new Map() });
    return { uploadId: "s1" };
  }
  resumeMultipartUpload(cle, suivi) {
    const envoi = this.suivis.get(cle + "|" + suivi);
    return {
      uploadPart: async (numero, corps) => {
        envoi.parties.set(numero, await new Response(corps).text());
        return { partNumber: numero, etag: "e" + numero };
      },
      complete: async (parties) => {
        await this.put(cle, parties.map((p) => envoi.parties.get(p.partNumber)).join(""), envoi.options);
        this.suivis.delete(cle + "|" + suivi);
      },
    };
  }
  async head(cle) { return this.objets.get(cle) || null; }
  async get(cle) {
    const o = this.objets.get(cle);
    return o ? { ...o, body: o.octets, json: async () => JSON.parse(new TextDecoder().decode(o.octets)) } : null;
  }
  async delete(cles) { for (const cle of [].concat(cles)) this.objets.delete(cle); }
  async list({ prefix, limit }) {
    const cles = [...this.objets.keys()].filter((c) => c.startsWith(prefix)).sort().slice(0, limit);
    return { objects: cles.map((c) => this.objets.get(c)) };
  }
}

let env;
const id = (n = 0, date = Date.now()) => `${9e12 - date + n}-${n.toString(16).padStart(16, "0")}`;
function appel(methode, chemin, corps, entetes = {}) {
  const taille = corps ? { "Content-Length": String(Buffer.byteLength(corps)) } : {};
  return app.fetch(new Request("https://x.test" + chemin, {
    method: methode, body: corps, headers: { ...taille, ...entetes },
  }), env);
}
const pc = (methode, chemin, corps, cle = CLE) =>
  appel(methode, "/pc/" + chemin, corps && JSON.stringify(corps), { Authorization: "Bearer " + cle });
const photo = (quel, jeton = JETON, entetes = {}) =>
  appel("PUT", `/p/${jeton}/envois/${quel}`, "octets", { "Content-Type": "image/jpeg", ...entetes });
const etats = async () => (await (await appel("GET", `/p/${JETON}/etat`)).json()).envois.map((e) => e.etat);

beforeEach(async () => {
  env = { BOITE: new FauxR2(), PC_CLE: CLE };
  await pc("PUT", "proches", [
    { pid: PID, nom: "Mamie", empreinte: empreinte(JETON) },
    { pid: "fff000fff000", nom: "Tata", empreinte: empreinte(AUTRE) },
  ]);
});

test("de l'envoi au cœur", async () => {
  const a = id();
  assert.equal((await photo(a)).status, 201);
  assert.deepEqual(await etats(), ["envoye"]);
  const { envois } = await (await pc("GET", "attente")).json();
  assert.equal(envois.length, 1);
  assert.equal(envois[0].pid, PID);
  assert.equal(envois[0].taille, 6);
  assert.equal(await (await pc("GET", `envois/${PID}/${a}`)).text(), "octets");
  await pc("POST", "etats", [{ id: a, pid: PID, recu: true }]);
  assert.deepEqual(await etats(), ["recu"]);
  assert.equal((await (await pc("GET", "attente")).json()).envois.length, 0);
  await pc("POST", "etats", [{ id: a, pid: PID, vu: true, coeur: true }]);
  assert.deepEqual(await etats(), ["coeur"]);
});

test("un nouvel essai du téléphone ne crée pas de doublon et n'efface pas le cœur", async () => {
  const a = id();
  await photo(a);
  await photo(a);
  assert.equal((await (await pc("GET", "attente")).json()).envois.length, 1);
  await pc("POST", "etats", [{ id: a, pid: PID, recu: true, coeur: true }]);
  await photo(a);
  assert.deepEqual(await etats(), ["coeur"]);
  assert.equal((await (await pc("GET", "attente")).json()).envois.length, 0);
});

test("chacun ne voit que ses photos", async () => {
  const a = id();
  await photo(a);
  await appel("PUT", `/p/${JETON}/miniatures/${a}`, "mini", { "Content-Type": "image/jpeg" });
  assert.equal((await appel("GET", `/p/${JETON}/miniatures/${a}`)).status, 200);
  assert.equal((await appel("GET", `/p/${AUTRE}/miniatures/${a}`)).status, 404);
  assert.deepEqual((await (await appel("GET", `/p/${AUTRE}/etat`)).json()).envois, []);
});

test("lien inconnu ou coupé", async () => {
  assert.equal((await appel("GET", `/p/${"c".repeat(32)}`)).status, 404);
  assert.equal((await appel("GET", `/p/${JETON}`)).status, 200);
  await pc("PUT", "proches", []);
  assert.equal((await appel("GET", `/p/${JETON}`)).status, 404);
  assert.equal((await photo(id())).status, 404);
});

test("ce qui est refusé à l'envoi", async () => {
  assert.equal((await photo(id(), JETON, { "Content-Type": "text/html" })).status, 415);
  assert.equal((await photo(id(), JETON, { "Content-Type": "image/svg+xml" })).status, 415);
  assert.equal((await photo(id(), JETON, { "Content-Length": String(TAILLES.photo + 1) })).status, 413);
  assert.equal((await photo(id(0, Date.now() - 10 * 86400e3))).status, 400);
  assert.equal((await photo("nimporte")).status, 404);
  assert.deepEqual(await etats(), []);
});

test("un lien qui fuite ne peut pas remplir le stockage", async () => {
  for (let i = 0; i < ENVOIS_PAR_JOUR; i++) await env.BOITE.put(`fiches/${PID}/${id(i)}`, "");
  assert.equal((await photo(id(ENVOIS_PAR_JOUR))).status, 429);
  assert.equal((await photo(id(1), AUTRE)).status, 201);
});

test("le côté PC exige la clé", async () => {
  assert.equal((await pc("GET", "attente", null, "x".repeat(40))).status, 401);
  assert.equal((await appel("GET", "/pc/attente")).status, 401);
  env.PC_CLE = undefined;
  assert.equal((await pc("GET", "attente")).status, 503);
});

test("retirer une photo l'efface partout", async () => {
  const a = id();
  await photo(a);
  await pc("POST", "etats", [{ id: a, pid: PID, retire: true }]);
  assert.deepEqual([...env.BOITE.objets.keys()], ["config/proches.json"]);
});

const envoyerJson = (chemin, corps) => appel("POST", `/p/${JETON}/${chemin}`, JSON.stringify(corps));

test("une vidéo part en morceaux, puis l'original s'efface une fois arrivée", async () => {
  const a = id();
  const debut = await envoyerJson(`videos/${a}`, { type: "video/quicktime", taille: 10 });
  const { suivi, morceau } = await debut.json();
  assert.equal(morceau, MORCEAU);
  const parties = [];
  for (const [n, bout] of ["12345", "67890"].entries()) {
    const r = await appel("PUT", `/p/${JETON}/videos/${a}/${n + 1}?suivi=${suivi}`, bout);
    parties.push(await r.json());
  }
  assert.deepEqual(await etats(), []);                      // rien avant la fin
  assert.equal((await envoyerJson(`videos/${a}/fin`, { suivi, parties })).status, 201);
  assert.equal((await envoyerJson(`videos/${a}/fin`, { suivi, parties })).status, 201);   // réponse perdue
  const { envois } = await (await pc("GET", "attente")).json();
  assert.equal(envois.length, 1);
  assert.deepEqual([envois[0].genre, envois[0].type, envois[0].taille], ["video", "video/quicktime", 10]);
  assert.equal(await (await pc("GET", `envois/${PID}/${a}`)).text(), "1234567890");
  await pc("POST", "etats", [{ id: a, pid: PID, recu: true }]);
  assert.equal(await env.BOITE.head(`envois/${PID}/${a}`), null);
  assert.deepEqual(await etats(), ["recu"]);
});

test("limites des vidéos", async () => {
  assert.equal((await envoyerJson(`videos/${id()}`, { type: "video/mp4", taille: TAILLES.video + 1 })).status, 413);
  assert.equal((await envoyerJson(`videos/${id()}`, { type: "image/png", taille: 5 })).status, 415);
  assert.equal((await photo(id(), JETON, { "Content-Type": "video/mp4" })).status, 415);
  for (let i = 0; i < VIDEOS_PAR_JOUR; i++) {
    assert.equal((await envoyerJson(`videos/${id(i)}`, { type: "video/mp4", taille: 5 })).status, 201);
  }
  assert.equal((await envoyerJson(`videos/${id(99)}`, { type: "video/mp4", taille: 5 })).status, 429);
});

const prises = async () => (await (await appel("GET", `/p/${JETON}/etat`)).json()).prises;
const prise = (quel, phrase) => photo(quel, JETON, { "Content-Type": "audio/mp4", "X-Ligne": phrase });

test("un message vocal et une phrase prêtée à l'app", async () => {
  await photo(id(1), JETON, { "Content-Type": "audio/webm;codecs=opus" });
  await prise(id(0), "coucou");
  assert.equal((await prise(id(2), "autre")).status, 400);
  const { envois } = await (await pc("GET", "attente")).json();
  assert.deepEqual(envois.map((e) => [e.genre, e.ligne]), [["vocal", undefined], ["vocal", "coucou"]]);
  assert.deepEqual(await etats(), ["envoye"]);              // la phrase n'est pas dans « Tes envois »
  assert.deepEqual(await prises(), { coucou: "envoye" });
});

test("refaire une phrase remplace la prise d'avant", async () => {
  const [un, deux] = [id(1), id(0)];
  await prise(un, "bravo");
  await prise(deux, "bravo");
  const { envois } = await (await pc("GET", "attente")).json();
  assert.deepEqual(envois.map((e) => e.id), [deux]);
  assert.equal(await env.BOITE.head(`envois/${PID}/${un}`), null);
  await pc("POST", "etats", [{ id: un, pid: PID, ligne: "bravo", illisible: true }]);   // trop tard
  assert.deepEqual(await prises(), { bravo: "envoye" });
  await pc("POST", "etats", [{ id: deux, pid: PID, ligne: "bravo", recu: true }]);
  assert.deepEqual(await prises(), { bravo: "recu" });
  await prise(deux, "bravo");                                // réponse perdue : rien ne repart
  assert.equal((await (await pc("GET", "attente")).json()).envois.length, 0);
});

test("la page reçoit la liste des phrases", async () => {
  const html = await (await appel("GET", `/p/${JETON}`)).text();
  assert.ok(html.includes("Coucou Manon !") && !html.includes("__PHRASES__") && !html.includes("__NONCE__"));
  assert.ok(html.includes("Ne plus me demander") && !/<(button|a)[^>]* on\w+=/.test(html));   // la CSP refuse les onclick
});

test("l'icône de l'écran d'accueil retient les autres profils", async () => {
  const lireManifeste = async (suite) => (await appel("GET", `/p/${JETON}/manifeste${suite}`)).json();
  const seul = await lireManifeste("");
  assert.equal(seul.start_url, `/p/${JETON}`);
  const deux = await lireManifeste(`?avec=${AUTRE},../pc,`);
  assert.equal(deux.start_url, `/p/${JETON}?avec=${AUTRE}`);
  assert.equal(deux.id, seul.id);          // la même icône, pas une deuxième
  assert.equal(deux.scope, "/p/");         // changer de profil reste dans l'app
  assert.equal((await appel("GET", `/p/${JETON}?avec=${AUTRE}`)).status, 200);
});

test("la photo de profil : une seule, que le PC vient chercher", async () => {
  const UN = id(1), DEUX = id(2);
  const visage = { "Content-Type": "image/jpeg", "X-Ligne": "visage" };
  const lireEtat = async () => (await appel("GET", `/p/${JETON}/etat`)).json();
  assert.equal((await lireEtat()).visage, null);
  assert.equal((await appel("GET", `/p/${JETON}/visage`)).status, 404);
  assert.equal((await appel("PUT", `/p/${JETON}/envois/${UN}`, "son", { ...visage, "Content-Type": "audio/mp4" })).status, 400);
  assert.equal((await appel("PUT", `/p/${JETON}/envois/${UN}`, "un", visage)).status, 201);
  assert.equal((await appel("PUT", `/p/${JETON}/envois/${DEUX}`, "deux", visage)).status, 201);

  const { envois } = await (await pc("GET", "attente")).json();
  assert.deepEqual(envois.map((e) => [e.id, e.genre, e.ligne]), [[DEUX, "photo", "visage"]]);
  assert.equal(await (await appel("GET", `/p/${JETON}/visage`)).text(), "deux");
  assert.equal((await appel("GET", `/p/${AUTRE}/visage`)).status, 404);

  await pc("POST", "etats", [{ id: DEUX, pid: PID, ligne: "visage", recu: true }]);
  const apres = await lireEtat();
  assert.deepEqual([apres.visage.etat, apres.envois, apres.prises], ["recu", [], {}]);
  await pc("POST", "etats", [{ id: DEUX, pid: PID, ligne: "visage", retire: true }]);
  assert.equal((await lireEtat()).visage, null);
  assert.equal((await appel("GET", `/p/${JETON}/visage`)).status, 404);
});
