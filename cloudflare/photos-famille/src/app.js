/* La boîte aux lettres de Manon.
 *
 * Un proche ouvre son lien (/p/<jeton>), envoie des photos, des vidéos, des messages
 * vocaux, ou prête sa voix à l'app (« Coucou Manon ! »). Le PC de Manon vient les
 * chercher (/pc/..., avec la clé PC_CLE) et renvoie « arrivée », « vue » et « cœur »,
 * que le proche voit sur sa page.
 *
 * Tout tient dans un seul espace R2 (BOITE) :
 *   config/proches.json        [{ pid, nom, empreinte }], envoyé par le PC
 *   envois/<pid>/<id>          le fichier d'origine (une vidéo est effacée une fois arrivée)
 *   miniatures/<pid>/<id>      la petite image montrée au proche
 *   fiches/<pid>/<id>          vide ; le genre et l'état sont dans ses métadonnées
 *   prises/<pid>/<phrase>      vide ; la dernière prise d'une phrase prêtée, { id, etat }
 *   prises/<pid>/visage        pareil, pour la photo de profil
 *   attente/<id>               vide ; présent tant que le PC n'a pas pris l'envoi
 *   debuts/<pid>/<id>          vide ; une vidéo commencée, pour en limiter le nombre
 *
 * <id> commence par une date inversée : la liste R2, triée par nom, donne donc
 * d'abord les envois les plus récents.
 */

const MO = 1024 * 1024;
/* Mêmes limites que TAILLES dans services/courrier.py et dans page.html. */
export const TAILLES = { photo: 40 * MO, vocal: 20 * MO, video: 500 * MO };
/* Cloudflare refuse plus de 100 Mo d'un coup : une vidéo part en morceaux. */
export const MORCEAU = 16 * MO;
export const VIDEOS_PAR_JOUR = 10;
const PRISE_MAX = 3 * MO;
const VISAGE = "visage";          // comme VISAGE dans services/courrier.py
const GENRES = { image: "photo", audio: "vocal", video: "video" };
export const MINIATURE_MAX = 200 * 1024;
export const ENVOIS_PAR_JOUR = 200;
const ENVOIS_AFFICHES = 40;
const PROFILS_MAX = 12;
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

function pageHtml(page, groupes) {
  const nonce = enHexa(crypto.getRandomValues(new Uint8Array(16)));
  // Fonctions : un « $ » dans une phrase ne doit pas être lu comme un motif.
  const html = page
    .replace("__PHRASES__", () => JSON.stringify(groupes).replaceAll("<", "\\u003c"))
    .replaceAll("__NONCE__", nonce);
  return new Response(html, {
    headers: {
      ...SECURITE,
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy":
        `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; ` +
        "img-src 'self' blob:; media-src blob:; connect-src 'self'; manifest-src 'self'; " +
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
    return { id, date: dateDe(id), etat: atteint, genre: meta.genre || "photo", ligne: meta.ligne };
  }).filter((envoi) => !envoi.ligne);      // premières prises, d'avant « prises/ »
  const racine = `prises/${proche.pid}/`;
  const dites = await boite.list({ prefix: racine, include: ["customMetadata"] });
  const prises = Object.fromEntries(dites.objects.map((o) => [o.key.slice(racine.length), o.customMetadata.etat]));
  const portrait = dites.objects.find((o) => o.key === racine + VISAGE);
  delete prises[VISAGE];
  return json({ nom: proche.nom, maintenant: Date.now(), envois, prises, visage: portrait ? portrait.customMetadata : null });
}

async function tropDEnvois(boite, prefixe, maximum) {
  const liste = await boite.list({ prefix: prefixe, limit: maximum });
  const dernier = liste.objects[maximum - 1];
  return !!dernier && dateDe(dernier.key.split("/").pop()) > Date.now() - JOUR;
}

function tailleAnnoncee(request, max) {
  const taille = Number(request.headers.get("Content-Length"));
  if (!Number.isInteger(taille) || taille <= 0) return { refus: erreur(411, "Taille du fichier inconnue.") };
  if (taille > max) return { refus: erreur(413, "Ce fichier est trop lourd.") };
  return { taille };
}

const dateValide = (id) => Math.abs(dateDe(id) - Date.now()) <= 2 * JOUR;

function genreDe(type) {
  const trouve = /^(image|audio|video)\/[a-z0-9.+-]+$/.exec(type);
  return trouve && type !== "image/svg+xml" ? GENRES[trouve[1]] : null;
}
const typeSimple = (brut) => String(brut || "").split(";")[0].trim().toLowerCase();

/* En dernier : le PC ne voit l'envoi qu'une fois complet. Un nouvel essai du téléphone,
 * après une coupure, repasse ici sans créer de doublon. */
async function mettreEnAttente(boite, proche, id, fiche, meta) {
  if (fiche && (fiche.customMetadata || {}).recu) return;
  await boite.put(`attente/${id}`, "", { customMetadata: { pid: proche.pid, ...meta } });
}

const TROP = "Beaucoup d'envois aujourd'hui ! La suite pourra partir demain.";

/* Une phrase prêtée à l'app, ou la photo de profil. La nouvelle prise remplace la précédente, arrivée ou non. */
async function recevoirPrise(boite, proche, id, phrase, genre, type, request) {
  const { taille, refus } = tailleAnnoncee(request, PRISE_MAX);
  if (refus) return refus;
  const cle = `prises/${proche.pid}/${phrase}`;
  const avant = await boite.head(cle);
  if (avant && avant.customMetadata.id === id && avant.customMetadata.etat !== "envoye") return json({ ok: true });
  await boite.put(`envois/${proche.pid}/${id}`, request.body, { httpMetadata: { contentType: type } });
  await boite.put(cle, "", { customMetadata: { id, etat: "envoye" } });
  if (avant && avant.customMetadata.id !== id) {
    const vieux = avant.customMetadata.id;
    await boite.delete([`attente/${vieux}`, `envois/${proche.pid}/${vieux}`]);
  }
  await mettreEnAttente(boite, proche, id, null, { genre, ligne: phrase, type, taille: String(taille) });
  return json({ ok: true }, 201);
}

async function recevoirFichier(boite, proche, id, request, phrases) {
  if (!dateValide(id)) return erreur(400, "Date d'envoi invalide.");
  const type = typeSimple(request.headers.get("Content-Type"));
  const genre = genreDe(type);
  if (genre !== "photo" && genre !== "vocal") return erreur(415, "Ce fichier n'est ni une photo ni un vocal.");
  const phrase = request.headers.get("X-Ligne");
  if (phrase) {
    if (phrase === VISAGE ? genre !== "photo" : genre !== "vocal" || !phrases.has(phrase)) return erreur(400, "Phrase inconnue.");
    return recevoirPrise(boite, proche, id, phrase, genre, type, request);
  }
  const { taille, refus } = tailleAnnoncee(request, TAILLES[genre]);
  if (refus) return refus;

  const cleFiche = `fiches/${proche.pid}/${id}`;
  const deja = await boite.head(cleFiche);
  if (!deja) {
    if (await tropDEnvois(boite, `fiches/${proche.pid}/`, ENVOIS_PAR_JOUR)) return erreur(429, TROP);
    await boite.put(`envois/${proche.pid}/${id}`, request.body, { httpMetadata: { contentType: type } });
    await boite.put(cleFiche, "", { customMetadata: { genre } });
  }
  await mettreEnAttente(boite, proche, id, deja, { genre, type, taille: String(taille) });
  return json({ ok: true }, 201);
}

/* ---- Vidéo : commencer, envoyer chaque morceau, terminer ---- */

async function commencerVideo(boite, proche, id, request) {
  if (!dateValide(id)) return erreur(400, "Date d'envoi invalide.");
  const demande = await request.json();
  const type = typeSimple(demande.type);
  if (genreDe(type) !== "video") return erreur(415, "Ce fichier n'est pas une vidéo.");
  if (!(demande.taille > 0 && demande.taille <= TAILLES.video)) return erreur(413, "Cette vidéo est trop lourde.");
  if (await tropDEnvois(boite, `debuts/${proche.pid}/`, VIDEOS_PAR_JOUR)) return erreur(429, TROP);
  await boite.put(`debuts/${proche.pid}/${id}`, "");
  const envoi = await boite.createMultipartUpload(`envois/${proche.pid}/${id}`, { httpMetadata: { contentType: type } });
  return json({ suivi: envoi.uploadId, morceau: MORCEAU }, 201);
}

async function recevoirMorceau(boite, proche, id, numero, request) {
  const suivi = new URL(request.url).searchParams.get("suivi") || "";
  if (!(numero >= 1 && numero <= Math.ceil(TAILLES.video / MORCEAU))) return erreur(400, "Morceau invalide.");
  const { refus } = tailleAnnoncee(request, MORCEAU);
  if (refus) return refus;
  const partie = await boite.resumeMultipartUpload(`envois/${proche.pid}/${id}`, suivi).uploadPart(numero, request.body);
  return json({ partNumber: partie.partNumber, etag: partie.etag }, 201);
}

async function terminerVideo(boite, proche, id, request) {
  const { suivi, parties } = await request.json();
  const cleFiche = `fiches/${proche.pid}/${id}`;
  const cleEnvoi = `envois/${proche.pid}/${id}`;
  const deja = await boite.head(cleFiche);
  if (deja && deja.customMetadata.recu) return json({ ok: true });
  let video = await boite.head(cleEnvoi);     // déjà assemblée si la réponse s'est perdue
  if (!video) {
    await boite.resumeMultipartUpload(cleEnvoi, String(suivi)).complete(parties);
    video = await boite.head(cleEnvoi);
  }
  if (!deja) await boite.put(cleFiche, "", { customMetadata: { genre: "video" } });
  const type = (video.httpMetadata || {}).contentType || "video/mp4";
  await mettreEnAttente(boite, proche, id, deja, { genre: "video", type, taille: String(video.size) });
  return json({ ok: true }, 201);
}

async function recevoirMiniature(boite, proche, id, request) {
  if (request.headers.get("Content-Type") !== "image/jpeg") return erreur(415, "Miniature JPEG attendue.");
  const { refus } = tailleAnnoncee(request, MINIATURE_MAX);
  if (refus) return refus;
  if (!(await boite.head(`fiches/${proche.pid}/${id}`))) return erreur(404, "Envoi inconnu.");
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

async function montrerVisage(boite, proche) {
  const prise = await boite.head(`prises/${proche.pid}/${VISAGE}`);
  const objet = prise && (await boite.get(`envois/${proche.pid}/${prise.customMetadata.id}`));
  if (!objet) return erreur(404, "Pas de photo de profil.");
  return new Response(objet.body, { headers: { ...SECURITE, "Content-Type": objet.httpMetadata.contentType } });
}

/* `avec` : les autres profils de ce téléphone. L'icône de l'écran d'accueil d'un iPhone a sa
 * propre mémoire ; elle les retrouve dans son adresse de départ. */
function manifeste(jeton, url) {
  const avec = (url.searchParams.get("avec") || "").split(",").filter((j) => RE_JETON.test(j)).slice(0, PROFILS_MAX);
  return new Response(
    JSON.stringify({
      name: "Pour Manon",
      short_name: "Manon",
      id: `/p/${jeton}`,
      start_url: `/p/${jeton}` + (avec.length ? `?avec=${avec.join(",")}` : ""),
      scope: "/p/",
      display: "standalone",
      background_color: "#fdf2f8",
      theme_color: "#fbc4cb",
      icons: [{ src: "/icone.png", sizes: "512x512", type: "image/png" }],
    }),
    { headers: { ...SECURITE, "Content-Type": "application/manifest+json" } },
  );
}

async function coteProche(request, boite, morceaux, { page, groupes, phrases }) {
  const [jeton, quoi, id, suite] = morceaux;
  const proche = await trouverProche(boite, jeton || "");
  const lecture = request.method === "GET";
  if (!proche) {
    if (quoi) return erreur(404, "Ce lien ne marche plus.");
    return new Response("Ce lien ne marche plus. Demande le nouveau à la famille de Manon.", {
      status: 404,
      headers: { ...SECURITE, "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  if (!quoi && lecture) return pageHtml(page, groupes);
  if (quoi === "etat" && lecture) return etat(boite, proche);
  if (quoi === "visage" && lecture) return montrerVisage(boite, proche);
  if (quoi === "manifeste" && lecture) return manifeste(jeton, new URL(request.url));
  if (id && RE_ID.test(id)) {
    if (quoi === "envois" && request.method === "PUT") return recevoirFichier(boite, proche, id, request, phrases);
    if (quoi === "videos" && request.method === "POST" && !suite) return commencerVideo(boite, proche, id, request);
    if (quoi === "videos" && request.method === "POST" && suite === "fin") return terminerVideo(boite, proche, id, request);
    if (quoi === "videos" && request.method === "PUT") return recevoirMorceau(boite, proche, id, Number(suite), request);
    if (quoi === "miniatures" && request.method === "PUT") return recevoirMiniature(boite, proche, id, request);
    if (quoi === "miniatures" && lecture) return montrerMiniature(boite, proche, id);
  }
  return erreur(404, "Page inconnue.");
}

/* ---------- Côté PC de Manon ---------- */

async function attente(boite) {
  const liste = await boite.list({ prefix: "attente/", limit: 100, include: ["customMetadata"] });
  // Du plus ancien au plus récent : les envois arrivent dans l'ordre d'envoi.
  const envois = liste.objects.reverse().map((objet) => {
    const id = objet.key.slice("attente/".length);
    const meta = objet.customMetadata;
    return {
      id, pid: meta.pid, type: meta.type, taille: Number(meta.taille), date: dateDe(id),
      genre: meta.genre || "photo", ligne: meta.ligne,
    };
  });
  return json({ envois });
}

/* L'état d'une phrase prêtée, sauf si une prise plus récente l'a déjà remplacée. */
async function noterPrise(boite, { id, pid, ligne, illisible, retire }) {
  const cle = `prises/${pid}/${ligne}`;
  const prise = await boite.head(cle);
  if (prise && prise.customMetadata.id === id) {
    if (retire) await boite.delete(cle);
    else await boite.put(cle, "", { customMetadata: { id, etat: illisible ? "illisible" : "recu" } });
  }
  await boite.delete(retire ? [`attente/${id}`, `envois/${pid}/${id}`] : `attente/${id}`);
}

async function noterEtats(boite, request, phrases) {
  const lignes = await request.json();
  if (!Array.isArray(lignes) || lignes.length > 10) return erreur(400, "10 états au plus par appel.");
  if (!lignes.every((l) => l && RE_ID.test(l.id) && RE_PID.test(l.pid))) return erreur(400, "État invalide.");
  for (const ligne of lignes) {
    if (ligne.ligne === VISAGE || phrases.has(ligne.ligne)) {
      await noterPrise(boite, ligne);
      continue;
    }
    const cle = `fiches/${ligne.pid}/${ligne.id}`;
    if (ligne.retire) {
      await boite.delete([
        `attente/${ligne.id}`,
        `envois/${ligne.pid}/${ligne.id}`,
        `miniatures/${ligne.pid}/${ligne.id}`,
        `debuts/${ligne.pid}/${ligne.id}`,
        cle,
      ]);
      continue;
    }
    const fiche = await boite.head(cle);
    if (fiche) {
      const meta = { ...fiche.customMetadata };
      for (const nom of ETATS) if (ligne[nom]) meta[nom] = "1";
      await boite.put(cle, "", { customMetadata: meta });
      // Les vidéos rempliraient vite les 10 Go gratuits, et le PC a sa copie.
      if (ligne.recu && meta.genre === "video") await boite.delete(`envois/${ligne.pid}/${ligne.id}`);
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

async function cotePc(request, env, morceaux, phrases) {
  const recu = /^Bearer (.+)$/.exec(request.headers.get("Authorization") || "");
  if (!env.PC_CLE || env.PC_CLE.length < 32) return erreur(503, "PC_CLE manque sur Cloudflare.");
  if (!recu || !(await memeSecret(recu[1], env.PC_CLE))) return erreur(401, "Clé refusée.");
  const boite = env.BOITE;
  const [quoi, pid, id] = morceaux;
  if (quoi === "attente" && request.method === "GET") return attente(boite);
  if (quoi === "etats" && request.method === "POST") return noterEtats(boite, request, phrases);
  if (quoi === "proches" && request.method === "PUT") return noterProches(boite, request);
  if (quoi === "envois" && request.method === "GET" && RE_PID.test(pid || "") && RE_ID.test(id || "")) {
    const objet = await boite.get(`envois/${pid}/${id}`);
    if (!objet) return erreur(404, "Fichier absent.");
    return new Response(objet.body, {
      headers: { ...SECURITE, "Content-Type": "application/octet-stream", "Content-Length": String(objet.size) },
    });
  }
  return erreur(404, "Adresse inconnue.");
}

/* `groupes` : data/phrases_famille.json, la liste partagée avec l'app. */
export function creer({ page, icone, groupes }) {
  const phrases = new Set(groupes.flatMap((g) => g.phrases.map((p) => p.id)));
  return {
    async fetch(request, env) {
      const [zone, ...morceaux] = new URL(request.url).pathname.split("/").filter(Boolean);
      try {
        if (zone === "p") return await coteProche(request, env.BOITE, morceaux, { page, groupes, phrases });
        if (zone === "pc") return await cotePc(request, env, morceaux, phrases);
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
