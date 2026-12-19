# Prompt Cursor — mises à jour de la nuit du 2026-12-13

Contexte : App Manon (Flask + Jinja, lancée en kiosque Chrome). Utilisatrice : Manon, adulte avec syndrome de Sotos et déficience intellectuelle ; elle ne sait pas lire de phrases mais connaît ses lettres. Principe directeur : la voix guide tout, pas d'écran « perdu », réussite visible. Référence : `docs/audit-educatif.md` + contre-expertise (décisions résumées ci-dessous, validées par Martin le 2026-12-13).

## Règles de travail

- Crée une branche `feat/nuit-2026-12-13` depuis `main`. Il y a des fichiers modifiés non commités dans le dépôt : **ne les revert pas, ne les commite pas**, ne touche qu'aux fichiers nécessaires. Un commit par point ci-dessous (message en français, clair).
- Ne lis jamais `.env` et n'y écris rien. Documente les nouvelles variables dans `README.md` et `.env.example`.
- Pas de nouvelle dépendance sauf nécessité (le SMTP se fait avec `smtplib` de la stdlib).
- Toute nouvelle phrase dite passe par le pipeline de voix existant : ajoute un item au catalogue de voix (comme les items existants, générés via `services/tts_mistral.synthesize` et résolus par `services/audio_catalog.resolve_audio(item_id, active_slug)`), régénérable depuis `/admin/voix`. Si le fichier n'existe pas encore, repli sur la synthèse vocale du navigateur (comportement actuel). Aucun appel réseau pendant le jeu.
- Un seul son à la fois : une nouvelle phrase coupe la précédente.
- Teste chaque page à la main après modification (pas d'erreur console, retour accueil fonctionnel).

## 1. Rapport hebdomadaire par e-mail

- Au démarrage de l'app (dans un thread pour ne pas retarder le lancement), si le dernier envoi date de plus de 7 jours (date stockée dans `database.json`, clé `weekly_report.last_sent`), envoyer un e-mail via SMTP Gmail (`smtp.gmail.com:587`, STARTTLS). Variables `.env` : `REPORT_SMTP_USER`, `REPORT_SMTP_PASSWORD` (mot de passe d'application), `REPORT_TO`. Si une variable manque ou si le réseau échoue : journaliser, ne rien bloquer, réessayer au prochain démarrage.
- Contenu (HTML simple + texte), calculé depuis `logs/clicks/*.jsonl` et `database.json` sur les 7 derniers jours :
  - temps passé par activité (estimé à partir des clics, sessions coupées après 5 min d'inactivité) et nombre de jours d'utilisation ;
  - activités préférées (classement) ;
  - évolution des niveaux : palier Écriture, niveau Compter (knower/phase), niveau Puzzle, score max Ballons ;
  - signaux de blocage : abandons répétés d'une activité, nombreux clics sur l'indice des Cartes, retours accueil très rapides.
- Pas de journal brut en pièce jointe, pas d'appel à une IA. Ajoute un bouton « Envoyer le rapport maintenant » dans l'admin pour tester.

## 2. De la voix partout

Phrases à ajouter au catalogue (texte exact, modifiable ensuite dans l'admin) :

- Accueil, à l'arrivée : « Bienvenue Manon ! Que veux-tu faire aujourd'hui ? » — une fois par ouverture de l'app (pas à chaque retour accueil ; au retour : « Que veux-tu faire maintenant ? »).
- À l'entrée de chaque menu ou page, une phrase courte qui nomme le lieu : « Les jeux ! Choisis un jeu. », « Les photos ! », « La musique ! », « Les vidéos ! », « Les histoires ! », « Le calendrier ! », « On écrit ! », « On compte ! ». Si la page joue déjà un audio automatiquement (ex. histoires), la phrase passe avant, puis l'audio de la page.
- Au début de chaque jeu, la consigne :
  - Ballons : « Attrape les ballons avant qu'ils touchent le plafond ! »
  - Puzzle : « Remets les morceaux à leur place ! »
  - Memory : « Trouve les deux images pareilles ! »
  - Cartes : « Glisse les cartes ! »
  - Voiture : « Conduis la voiture et ramasse les pièces ! »
  - Chat : « Occupe-toi du chat ! »
- Réussites : « Bravo Manon ! » en fin de partie (puzzle fini, memory fini, etc.).

## 3. Puzzle : difficulté qui monte toute seule

- Départ en 3×3. Niveaux : 3×3 → 4×4 → 5×5 → 6×6.
- +1 niveau après 3 puzzles finis d'affilée sans abandon ; −1 niveau après 2 abandons (sortie avant la fin). Pas de chrono.
- Niveau stocké dans `database.json` (`puzzle_config.level`), visible et verrouillable dans l'admin (même logique que `/admin/paliers`).

## 4. Memory

- 1 joueur par défaut (`memory_config.num_players = 1`). Un petit bouton discret (coin de l'écran, icône 👥) permet de passer à 2 joueurs pour la partie en cours.
- Voix à chaque carte retournée : « Coucou ! » par défaut (voir point 8 pour le prénom).

## 5. Cartes (solitaire)

- Garder le Klondike tel quel. Glisser libre : quand Manon lâche une carte n'importe où, la carte part toute seule vers une place valide (priorité : fondation, puis colonne), avec un son doux. S'il n'y a aucune place valide, elle revient doucement à sa place, sans rouge ni son d'erreur.
- Ajouter un second jeu « Trier les cartes » (lien depuis le menu des jeux ou depuis les Cartes) : grandes cartes une par une, 2 tas (rouge / noir), aimant large ; une carte posée sur le mauvais tas glisse doucement vers le bon ; voix « Rouge ! » / « Noir ! » à chaque carte posée ; fin après 10 cartes avec « Bravo Manon ! ».

## 6. Ballons

- Garder le plafond (il montre la règle).
- 3 cœurs visibles. À chaque ballon qui touche le plafond : un cœur part et la voix dit « Attention ! ».
- À zéro cœur : pas d'écran « perdu ». La voix dit « On recommence ! », les cœurs reviennent et la partie repart un cran plus lentement (réutiliser la difficulté adaptative si elle existe, sinon réduire la vitesse de 20 %).
- Garder score et record.

## 7. Bouton maison

- Partout (pages Jinja via `base.html` **et** jeux dans `games/*/index.html` qui utilisent aujourd'hui l'emoji 🏠), utiliser l'icône dessinée `static/uploads/icones/MAISON.png`, en 72 × 72 px minimum, même position partout.
- Supprimer `templates/writing_game.html` (code mort) et toute route qui n'y mène plus.

## 8. Mécanisme « personnes sur les photos » (préparation)

- Ajouter un champ `personnes` (liste de prénoms) aux photos dans `database.json`, éditable dans l'admin des photos (champ texte, prénoms séparés par des virgules).
- Pour chaque prénom distinct, générer un item de voix « prenom:<Prénom> » (texte = le prénom), via le pipeline du point 2.
- Memory : si la photo de la carte a exactement une personne et que l'audio du prénom existe, dire le prénom à la place de « Coucou ! ».
- Préparer une fonction réutilisable `photos_with_person()` pour plus tard (ballons-photos « Attrape Mamie ! »), sans l'activer dans les Ballons cette nuit.

## Fin de nuit

- Liste dans `docs/CHANGELOG-2026-12-13.md` ce qui a été fait, ce qui reste, et ce que Martin doit faire : créer l'adresse Gmail dédiée + mot de passe d'application, remplir les 3 variables dans le `.env` du PC de Manon, nommer les personnes sur les photos, régénérer les voix depuis `/admin/voix`.
- Ne merge pas dans `main` : Martin relira la branche.
