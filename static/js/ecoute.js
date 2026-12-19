/* Écoute : est-ce que Manon a parlé ? Rien de plus.
 *
 * On mesure le volume du micro dans la bande de la voix. Le son n'est ni
 * enregistré, ni envoyé, ni transcrit : il est jeté à chaque mesure.
 * Le seuil suit le bruit de la pièce. Une toux ou la télévision peuvent
 * passer pour une voix : c'est voulu, un doute profite toujours à Manon.
 */
(function () {
  if (window.ManonEcoute) return;

  var PAS = 20;              // ms entre deux mesures
  var VOIX_MIN = 160;        // ms de voix cumulées…
  var FENETRE = 600;         // …sur cette durée : un clic ou un choc ne suffit pas
  var PLANCHERS = { basse: 0.022, normale: 0.010, haute: 0.005 };

  var flux = null;
  var contexte = null;
  var analyseur = null;
  var horloge = null;
  var bruit = 0.004;
  var enCours = null;

  function possible() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  /* Vrai si le micro est déjà autorisé : le jeu ne montre jamais de demande à Manon. */
  function autorise() {
    if (!possible() || !navigator.permissions) return Promise.resolve(false);
    return navigator.permissions.query({ name: "microphone" })
      .then(function (etat) { return etat.state === "granted"; })
      .catch(function () { return false; });
  }

  function mesurer() {
    var tampon = new Float32Array(analyseur.fftSize);
    analyseur.getFloatTimeDomainData(tampon);
    var somme = 0;
    for (var i = 0; i < tampon.length; i++) somme += tampon[i] * tampon[i];
    return Math.sqrt(somme / tampon.length);
  }

  function tic() {
    if (!analyseur) return;
    var volume = mesurer();
    // Le bruit de fond descend vite et remonte lentement : la voix ne le relève pas.
    if (volume < bruit) bruit += (volume - bruit) * 0.2;
    else bruit = Math.min(0.05, bruit * 1.002 + 0.000002);
    if (enCours) enCours(volume);
  }

  /* `demander` : vrai seulement dans l'admin, où la demande de Chrome peut s'afficher. */
  function ouvrir(demander) {
    if (analyseur) return Promise.resolve(true);
    if (!possible()) return Promise.resolve(false);
    return (demander ? Promise.resolve(true) : autorise()).then(function (oui) {
      if (!oui) return false;
      return navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false }
      }).then(function (media) {
        flux = media;
        contexte = new (window.AudioContext || window.webkitAudioContext)();
        if (contexte.state === "suspended") contexte.resume();
        var source = contexte.createMediaStreamSource(media);
        var grave = contexte.createBiquadFilter();
        grave.type = "highpass";
        grave.frequency.value = 120;
        var aigu = contexte.createBiquadFilter();
        aigu.type = "lowpass";
        aigu.frequency.value = 3800;
        analyseur = contexte.createAnalyser();
        analyseur.fftSize = 1024;
        source.connect(grave);
        grave.connect(aigu);
        aigu.connect(analyseur);
        bruit = 0.004;
        horloge = setInterval(tic, PAS);
        return true;
      });
    }).catch(function () { fermer(); return false; });
  }

  function fermer() {
    clearInterval(horloge);
    horloge = null;
    analyseur = null;
    if (flux) flux.getTracks().forEach(function (piste) { piste.stop(); });
    flux = null;
    if (contexte) { try { contexte.close(); } catch (e) {} }
    contexte = null;
    if (enCours) enCours(null);
  }

  /* Attend une voix pendant `duree` ms. Promesse : vrai si elle a parlé.
   * options.niveau(volume, seuil) suit le volume ; options.arret reçoit une fonction pour couper court. */
  function attendreVoix(duree, options) {
    options = options || {};
    if (!analyseur) return Promise.resolve(false);
    if (enCours) enCours(null);
    return new Promise(function (resolve) {
      var mesures = [];
      var fini = false;
      function finir(entendu) {
        if (fini) return;
        fini = true;
        clearTimeout(limite);
        enCours = null;
        resolve(entendu);
      }
      var limite = setTimeout(function () { finir(false); }, duree);
      if (options.arret) options.arret(function () { finir(false); });
      enCours = function (volume) {
        if (volume === null) { finir(false); return; }
        var seuil = Math.max(PLANCHERS[options.sensibilite] || PLANCHERS.normale, bruit * 3);
        if (options.niveau) options.niveau(volume, seuil);
        mesures.push(volume > seuil ? 1 : 0);
        if (mesures.length > FENETRE / PAS) mesures.shift();
        var total = 0;
        for (var i = 0; i < mesures.length; i++) total += mesures[i];
        if (total * PAS >= VOIX_MIN) finir(true);
      };
    });
  }

  window.addEventListener("pagehide", fermer);

  window.ManonEcoute = {
    autorise: autorise,
    ouvrir: ouvrir,
    fermer: fermer,
    ouvert: function () { return !!analyseur; },
    attendreVoix: attendreVoix
  };
})();
