/* La boîte aux lettres de Manon.
 *
 * Un proche ouvre son lien (/p/<jeton>), choisit des photos, les envoie. Le PC de
 * Manon vient les chercher (/pc/..., avec la clé PC_CLE) et renvoie « arrivée »,
 * « vue » et « cœur », que le proche voit sur sa page.
 *
 * Tout tient dans un seul espace R2 (BOITE) :
 *   config/proches.json        [{ pid, nom, empreinte }], envoyé par le PC
 *   envois/<pid>/<id>          la photo d'origine
 *   miniatures/<pid>/<id>      la petite image montrée au proche
 *   fiches/<pid>/<id>          vide ; l'état est dans ses métadonnées
 *   attente/<id>               vide ; présent tant que le PC n'a pas pris la photo
 *
 * <id> commence par une date inversée : la liste R2, triée par nom, donne donc
 * d'abord les envois les plus récents.
 */

export const TAILLE_MAX = 40 * 1024 * 1024;
export const MINIATURE_MAX = 200 * 1024;
export const ENVOIS_PAR_JOUR = 200;
const ENVOIS_AFFICHES = 40;
const HORIZON = 9e12;
const JOUR = 24 * 3600 * 1000;
const ETATS = ["recu", "vu", "coeur", "illisible"];

const RE_JETON = /^[A-Za-z0-9_-]{20,64}$/;
const RE_PID = /^[a-z0-9]{6,32}$/;
const RE_ID = /^(\d{13})-[0-9a-f]{16}$/;

const SECURITE = {
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Robots-Tag": "noindex, nofollow",
};

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { ...SECURITE, "Content-Type": "application/json; charset=utf-8" },
  });
const erreur = (status, message) => json({ erreur: message }, status);

const dateDe = (id) => HORIZON - Number(RE_ID.exec(id)[1]);

async function sha256(texte) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texte)));
}
const enHexa = (octets) => [...octets].map((o) => o.toString(16).padStart(2, "0")).join("");

/* Comparer les empreintes, sans s'arrêter à la première différence. */
async function memeSecret(a, b) {
  const [x, y] = await Promise.all([sha256(a), sha256(b)]);
  let ecart = 0;
  for (let i = 0; i < x.length; i++) ecart |= x[i] ^ y[i];
  return ecart === 0;
}

async function lireProches(boite) {
  const objet = await boite.get("config/proches.json");
  return objet ? objet.json() : [];
}

async function trouverProche(boite, jeton) {
  if (!RE_JETON.test(jeton)) return null;
  const empreinte = enHexa(await sha256(jeton));
  return (await lireProches(boite)).find((p) => p.empreinte === empreinte) || null;
}

/* ---------- Côté proche ---------- */

function pageHtml(page) {
  const nonce = enHexa(crypto.getRandomValues(new Uint8Array(16)));
  return new Response(page.replaceAll("__NONCE__", nonce), {
    headers: {
      ...SECURITE,
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy":
        `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; ` +
        "img-src 'self' blob:; connect-src 'self'; manifest-src 'self'; " +
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    },
  });
}

async function etat(boite, proche) {
  const liste = await boite.list({
    prefix: `fiches/${proche.pid}/`,
    limit: ENVOIS_AFFICHES,
    include: ["customMetadata"],
  });
  const envois = liste.objects.map((objet) => {
    const id = objet.key.split("/").pop();
    const meta = objet.customMetadata || {};
    const atteint = ["illisible", "coeur", "vu", "recu"].find((nom) => meta[nom]) || "envoye";
    return { id, date: dateDe(id), etat: atteint };
  });
  return json({ nom: proche.nom, maintenant: Date.now(), envois });
}

async function tropDEnvois(boite, pid) {
  const liste = await boite.list({ prefix: `fiches/${pid}/`, limit: ENVOIS_PAR_JOUR });
  const dernier = liste.objects[ENVOIS_PAR_JOUR - 1];
  return !!dernier && dateDe(dernier.key.split("/").pop()) > Date.now() - JOUR;
}

function tailleAnnoncee(request, max) {
  const taille = Number(request.headers.get("Content-Length"));
  if (!Number.isInteger(taille) || taille <= 0) return { refus: erreur(411, "Taille du fichier inconnue.") };
  if (taille > max) return { refus: erreur(413, "Cette photo est trop lourde.") };
  return { taille };
}

async function recevoirPhoto(boite, proche, id, request) {
  if (Math.abs(dateDe(id) - Date.now()) > 2 * JOUR) return erreur(400, "Date d'envoi invalide.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (!/^image\/[a-z0-9.+-]+$/.test(type) || type === "image/svg+xml") {
    return erreur(415, "Ce fichier n'est pas une photo.");
  }
  const { taille, refus } = tailleAnnoncee(request, TAILLE_MAX);
  if (refus) return refus;

  const cleFiche = `fiches/${proche.pid}/${id}`;
  const dejaLa = await boite.head(cleFiche);
  if (!dejaLa) {
    if (await tropDEnvois(boite, proche.pid)) {
      return erreur(429, "Beaucoup de photos aujourd'hui ! La suite pourra partir demain.");
    }
    await boite.put(`envois/${proche.pid}/${id}`, request.body, { httpMetadata: { contentType: type } });
    await boite.put(cleFiche, "", { customMetadata: {} });
  }
  // En dernier : le PC ne voit la photo qu'une fois complète. Un nouvel essai du
  // téléphone, après une coupure, repasse ici sans créer de doublon.
  if (!dejaLa || !(dejaLa.customMetadata || {}).recu) {
    await boite.put(`attente/${id}`, "", { customMetadata: { pid: proche.pid, type, taille: String(taille) } });
  }
  return json({ ok: true }, 201);
}

async function recevoirMiniature(boite, proche, id, request) {
  if (request.headers.get("Content-Type") !== "image/jpeg") return erreur(415, "Miniature JPEG attendue.");
  const { refus } = tailleAnnoncee(request, MINIATURE_MAX);
  if (refus) return refus;
  if (!(await boite.head(`fiches/${proche.pid}/${id}`))) return erreur(404, "Photo inconnue.");
  await boite.put(`miniatures/${proche.pid}/${id}`, request.body, { httpMetadata: { contentType: "image/jpeg" } });
  return json({ ok: true }, 201);
}

async function montrerMiniature(boite, proche, id) {
  const objet = await boite.get(`miniatures/${proche.pid}/${id}`);
  if (!objet) return erreur(404, "Pas de miniature.");
  return new Response(objet.body, {
    headers: { ...SECURITE, "Content-Type": "image/jpeg", "Cache-Control": "private, max-age=604800" },
  });
}

function manifeste(jeton) {
  return new Response(
    JSON.stringify({
      name: "Photos pour Manon",
      short_name: "Manon",
      start_url: `/p/${jeton}`,
      scope: `/p/${jeton}`,
      display: "standalone",
      background_color: "#fdf2f8",
      theme_color: "#fbc4cb",
      icons: [{ src: "/icone.png", sizes: "512x512", type: "image/png" }],
    }),
    { headers: { ...SECURITE, "Content-Type": "application/manifest+json" } },
  );
}

async function coteProche(request, boite, morceaux, page) {
  const [jeton, quoi, id] = morceaux;
  const proche = await trouverProche(boite, jeton || "");
  const lecture = request.method === "GET";
  if (!proche) {
    if (quoi) return erreur(404, "Ce lien ne marche plus.");
    return new Response("Ce lien ne marche plus. Demande le nouveau à la famille de Manon.", {
      status: 404,
      headers: { ...SECURITE, "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  if (!quoi && lecture) return pageHtml(page);
  if (quoi === "etat" && lecture) return etat(boite, proche);
  if (quoi === "manifeste" && lecture) return manifeste(jeton);
  if (id && RE_ID.test(id)) {
    if (quoi === "envois" && request.method === "PUT") return recevoirPhoto(boite, proche, id, request);
    if (quoi === "miniatures" && request.method === "PUT") return recevoirMiniature(boite, proche, id, request);
    if (quoi === "miniatures" && lecture) return montrerMiniature(boite, proche, id);
  }
  return erreur(404, "Page inconnue.");
}

/* ---------- Côté PC de Manon ---------- */

async function attente(boite) {
  const liste = await boite.list({ prefix: "attente/", limit: 100, include: ["customMetadata"] });
  // Du plus ancien au plus récent : les photos arrivent dans l'ordre d'envoi.
  const envois = liste.objects.reverse().map((objet) => {
    const id = objet.key.slice("attente/".length);
    const meta = objet.customMetadata;
    return { id, pid: meta.pid, type: meta.type, taille: Number(meta.taille), date: dateDe(id) };
  });
  return json({ envois });
}

async function noterEtats(boite, request) {
  const lignes = await request.json();
  if (!Array.isArray(lignes) || lignes.length > 10) return erreur(400, "10 états au plus par appel.");
  if (!lignes.every((l) => l && RE_ID.test(l.id) && RE_PID.test(l.pid))) return erreur(400, "État invalide.");
  for (const ligne of lignes) {
    const cle = `fiches/${ligne.pid}/${ligne.id}`;
    if (ligne.retire) {
      await boite.delete([
        `attente/${ligne.id}`,
        `envois/${ligne.pid}/${ligne.id}`,
        `miniatures/${ligne.pid}/${ligne.id}`,
        cle,
      ]);
      continue;
    }
    const fiche = await boite.head(cle);
    if (fiche) {
      const meta = { ...fiche.customMetadata };
      for (const nom of ETATS) if (ligne[nom]) meta[nom] = "1";
      await boite.put(cle, "", { customMetadata: meta });
    }
    if (ligne.recu || ligne.illisible) await boite.delete(`attente/${ligne.id}`);
  }
  return json({ ok: true });
}

async function noterProches(boite, request) {
  const proches = await request.json();
  const valide =
    Array.isArray(proches) &&
    proches.length <= 100 &&
    proches.every(
      (p) =>
        p && RE_PID.test(p.pid) && /^[0-9a-f]{64}$/.test(p.empreinte) &&
        typeof p.nom === "string" && p.nom.length > 0 && p.nom.length <= 40,
    );
  if (!valide) return erreur(400, "Liste des proches invalide.");
  const propres = proches.map(({ pid, nom, empreinte }) => ({ pid, nom, empreinte }));
  await boite.put("config/proches.json", JSON.stringify(propres));
  return json({ ok: true });
}

async function cotePc(request, env, morceaux) {
  const recu = /^Bearer (.+)$/.exec(request.headers.get("Authorization") || "");
  if (!env.PC_CLE || env.PC_CLE.length < 32) return erreur(503, "PC_CLE manque sur Cloudflare.");
  if (!recu || !(await memeSecret(recu[1], env.PC_CLE))) return erreur(401, "Clé refusée.");
  const boite = env.BOITE;
  const [quoi, pid, id] = morceaux;
  if (quoi === "attente" && request.method === "GET") return attente(boite);
  if (quoi === "etats" && request.method === "POST") return noterEtats(boite, request);
  if (quoi === "proches" && request.method === "PUT") return noterProches(boite, request);
  if (quoi === "envois" && request.method === "GET" && RE_PID.test(pid || "") && RE_ID.test(id || "")) {
    const objet = await boite.get(`envois/${pid}/${id}`);
    if (!objet) return erreur(404, "Photo absente.");
    return new Response(objet.body, {
      headers: { ...SECURITE, "Content-Type": "application/octet-stream", "Content-Length": String(objet.size) },
    });
  }
  return erreur(404, "Adresse inconnue.");
}

export function creer({ page, icone }) {
  return {
    async fetch(request, env) {
      const [zone, ...morceaux] = new URL(request.url).pathname.split("/").filter(Boolean);
      try {
        if (zone === "p") return await coteProche(request, env.BOITE, morceaux, page);
        if (zone === "pc") return await cotePc(request, env, morceaux);
        if (zone === "icone.png") {
          return new Response(icone, { headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=604800" } });
        }
        return erreur(404, "Page inconnue.");
      } catch (exc) {
        console.error(exc);
        return erreur(500, "Petit souci. Réessaie dans un instant.");
      }
    },
  };
}
