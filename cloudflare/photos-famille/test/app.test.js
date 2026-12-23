/* node --test, sans rien installer : un faux R2 en mémoire remplace Cloudflare. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { beforeEach, test } from "node:test";
import { creer, ENVOIS_PAR_JOUR, TAILLE_MAX } from "../src/app.js";

const JETON = "a".repeat(32);
const AUTRE = "b".repeat(32);
const PID = "abc123def456";
const CLE = "k".repeat(40);
const app = creer({ page: "<script nonce=\"__NONCE__\"></script>", icone: new Uint8Array(1) });
const empreinte = (t) => createHash("sha256").update(t).digest("hex");

class FauxR2 {
  objets = new Map();
  async put(cle, corps, options = {}) {
    const octets = new Uint8Array(await new Response(corps).arrayBuffer());
    this.objets.set(cle, { key: cle, size: octets.length, octets, customMetadata: options.customMetadata || {} });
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
  assert.equal((await photo(id(), JETON, { "Content-Length": String(TAILLE_MAX + 1) })).status, 413);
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
