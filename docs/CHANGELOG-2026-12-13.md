# Nuit du 2026-12-13 — ce qui a changé

Branche : `feat/nuit-2026-12-13`, partie de `main` (59b823c). Non fusionnée : à relire.

## Ce qui a été fait (un commit par point)

| Point | Commit | En bref |
|---|---|---|
| 2. Voix partout | `Voix : accueil, nom du lieu…` | 22 nouvelles phrases dans `data/phrases.json` (catalogue de voix). `static/js/voix.js` : un seul son à la fois, repli sur la voix du navigateur si le fichier n'existe pas, la phrase d'entrée passe avant l'audio de la page. « Bienvenue Manon ! » une fois par ouverture, puis « Que veux-tu faire maintenant ? ». Nom du lieu à l'entrée des menus, consigne au début de chaque jeu, « Bravo Manon ! » en fin de puzzle, memory, cartes, tri. |
| 7. Bouton maison | `Bouton maison : l'icône dessinée…` + correctif | `MAISON.png` en 72 × 72 px, coin haut gauche, au même endroit dans les pages et dans les jeux (`static/css/maison.css`). `templates/writing_game.html` et la route `/api/writing/next` (qui ne servait qu'à lui) supprimés. |
| 3. Puzzle | `Puzzle : la grille grandit toute seule…` | Départ 3×3, jusqu'à 6×6. +1 après 3 puzzles finis d'affilée, −1 après 2 abandons. Remélanger (🔀) ne compte pas. Niveau visible et verrouillable dans `/admin/puzzle`. |
| 4 + 8. Memory et prénoms | `Memory à un joueur et prénoms…` | Memory à 1 joueuse ; bouton 👥 discret (haut droite) pour passer à 2 pendant la partie. « Coucou ! » à chaque carte, ou le prénom si la photo a une seule personne et que sa voix existe. Champ « Personnes » dans l'admin des photos ; chaque prénom devient une voix `prenom:<Prénom>`. `photos_with_person()` prête, pas branchée dans les Ballons. (Points 4 et 8 dans un seul commit : ils touchent les mêmes lignes du Memory.) |
| 5. Cartes | `Cartes : glisser libre…` | Glisser libre : la carte lâchée n'importe où part toute seule vers une place valide, sinon revient doucement. Plus de son d'erreur. Nouveau jeu « TRIER » (rouge / noir, 10 cartes) dans le menu des jeux. |
| 6. Ballons | `Ballons : trois cœurs…` | 3 cœurs. Plafond touché : un cœur part, « Attention ! ». À zéro : « On recommence ! », les cœurs reviennent, 20 % plus lent. Score et record gardés (record aussi dans `database.json`). |
| 1. Rapport | `Rapport hebdomadaire par e-mail…` | Envoi au démarrage si plus de 7 jours. Aperçu et bouton « Envoyer le rapport maintenant » dans `/admin/rapport`. Échecs dans `logs/rapport.log`. |
| Tests | `…et tests de la nuit` | `tests/test_nuit_2026_12_13.py` (8 tests). Toute la suite passe (81 tests). |

Décisions prises en route :

- Les deux lanceurs `.bat` ouvrent maintenant Chrome avec `--autoplay-policy=no-user-gesture-required`. Sans ça, Chrome bloque la phrase d'accueil tant que Manon n'a pas touché l'écran. Si un son est quand même bloqué, il part au premier toucher.
- Texte de la consigne du tri (non prévu dans le prompt) : « Les rouges ici, les noires là ! ». Modifiable dans `/admin/voix`.
- Dans le tri, un tap sur la carte l'envoie directement sur le bon tas. Taper un tas y pose la carte.
- `memory_config.num_players` est passé à 1 dans le `database.json` de ce PC. Le choix « à deux » de l'admin Memory est remplacé par le bouton 👥 du jeu.
- `/api/check_word` n'est plus appelé nulle part, mais n'avait pas de lien avec `writing_game.html`. Je l'ai laissé.
- Le journal compte maintenant les parties : fin, abandon, score des Ballons (événement `partie`). Le rapport s'en sert.

## Ce qui reste

- Les nouvelles voix ne sont pas encore générées (pas d'appel à Mistral cette nuit). En attendant, le navigateur lit les phrases avec sa propre voix.
- Le rapport n'a pas été envoyé pour de vrai : il n'y a pas encore d'adresse Gmail. Le chemin d'envoi a été testé avec un faux serveur SMTP.
- Ballons-photos (« Attrape Mamie ! ») : la fonction est prête, le jeu n'est pas fait.
- La branche part de `main` : elle ne contient pas encore `feat/voiture-difficulte` ni le travail non commité (Compter, enregistrement de la voix…). Ces fichiers sont toujours dans le dossier, intacts et non commités.

## Ce que Martin doit faire

1. Créer une adresse Gmail dédiée, activer la validation en 2 étapes, puis créer un mot de passe d'application (Compte Google → Sécurité → Mots de passe des applications).
2. Dans le `.env` du PC de Manon, remplir `REPORT_SMTP_USER`, `REPORT_SMTP_PASSWORD` et `REPORT_TO` (voir `.env.example`), puis cliquer « Envoyer le rapport maintenant » dans `/admin/rapport`.
3. Écrire les prénoms des personnes sur les photos (admin → Gérer les Photos, colonne « Personnes », prénoms séparés par des virgules).
4. Régénérer les voix dans `/admin/voix` → la voix active → « Régénérer seulement ce qui a changé ». Ça crée les nouvelles phrases et les prénoms.

## À tester

- Accueil : « Bienvenue Manon ! » au lancement, « Que veux-tu faire maintenant ? » au retour.
- Chaque menu dit son nom. Dans Musique, la musique démarre après la phrase.
- Bouton maison : même place et même taille partout, jeux compris.
- Puzzle : finir 3 puzzles fait passer en 4×4. Sortir 2 fois avant la fin fait redescendre. Vérifier dans `/admin/puzzle`.
- Memory : « Coucou ! » à chaque carte. Le bouton 👥 fait apparaître le joueur 2.
- Cartes : glisser une carte n'importe où, puis une carte qui ne va nulle part (elle doit revenir sans bruit d'erreur).
- Trier : poser une carte sur le mauvais tas (elle glisse vers le bon). « Bravo » après 10 cartes.
- Ballons : laisser monter 3 ballons (« Attention ! » deux fois, puis « On recommence ! »).
