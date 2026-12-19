Tu es un développeur senior spécialisé en accessibilité numérique. Je développe une application pour ma sœur Manon (18 ans, syndrome de Sotos, handicap mental lourd) : mobilité normale, réflexion limitée. Le syndrome de Sotos associe une faiblesse marquée du raisonnement quantitatif et du graphisme, une parole expressive lente, et un relatif appui sur le langage entendu et la reconnaissance d'images familières. Les nombres se travaillent donc avec des objets identiques, toujours visibles, une consigne vocale courte dite avant l'image, et un geste large (taper, déplacer) — pas en lui faisant écrire ou dire vite le chiffre. L'objectif de la section « Jeux » est qu'elle puisse s'y perdre volontairement dans des mini-jeux très simples, sans jamais être mise en échec.

## 0. Analyse préliminaire (à faire AVANT toute modification)
1. Lis le README.md à la racine du repo et explore la structure du projet. Identifie la stack (React Native / Flutter / web / hybride) et la manière dont les écrans et la navigation sont organisés.
2. Ne modifie AUCUN fichier existant en dehors du périmètre décrit ci-dessous sans me demander d'abord.
3. Crée une branche git dédiée : git checkout -b feat/integrate-accessible-games.

## 1. Contraintes d'accessibilité OBLIGATOIRES (profil cible)
- Un seul tap/clic par action. Jamais de drag précis, de double-tap, de geste swipe complexe, ni de timing serré obligatoire.
- Grosses cibles : minimum 72×72 px (idéalement plein-écran ou demi-écran), contraste élevé, pas de petit texte.
- Jamais d'écran « perdu » / game over. Une erreur ou une inaction ne doit jamais bloquer ni pénaliser. Score affiché en gros et facultatif, jamais négatif.
- Renforcement positif immédiat : son + animation + éventuellement vibration à chaque action réussie (WebAudio API, pas de fichiers requis).
- Navigation ultra-simple : un seul gros bouton « Accueil » fixe (≥64 px) toujours visible en haut à gauche de chaque jeu pour revenir au menu. Plein écran, orientation verrouillée, pas de scroll.
- Tous les jeux doivent tourner hors-ligne, sans pub, sans compte, sans analytics.

## 2. Les 5 jeux à intégrer (projets GitHub open source)
Clone (ou copie le code source de) chacun de ces repos dans un dossier dédié, puis ADAPTE-les selon les règles ci-dessous. Vérifie le fichier LICENSE de chaque repo avant ; si une licence est absente ou incompatible (ex. GPLv3 pour un usage commercial), note-le dans un fichier games/LICENCES.md et propose une alternative MIT ou un code maison.

| # | Jeu | Repo GitHub | Adaptations requises |
|---|---|---|---|
| 1 | Puzzle « pièces à côté » | github.com/paoahu/Puzzle (grille 3×2 drag&drop) — alternative : reuben-bradley/dragndrop-puzzle | Les pièces démarrent À CÔTÉ de leur emplacement (jamais mélangées). Pas de rotation. Cibles énormes, snap automatique dès que la pièce est proche de sa case. Image simple et colorée. 3×2 max. |
| 2 | Petite voiture | github.com/palajinithin-bit/2d-car-racing-game — alternative plus simple : usually-dev/Car-Dodge-game ou krishrathi1/Car-Game | Un seul bouton « Avancer ». La voiture avance toute seule ; on déplace latéralement avec de gros boutons ◀ ▶ (ou tap gauche/droite de l'écran). Supprimer les adversaires IA, vitesse lente, obstacles gros et rares. Jamais de game over : toucher un obstacle = petit son + la voiture repart. |
| 3 | S'occuper d'un chat | github.com/NoizceEra/solera-tamagotchi (Tamagotchi-like pur HTML/CSS/JS) | Réduire à 3–4 gros boutons ronds (🍖 nourrir, 🎾 jouer, 😴 dormir, 🖐 caresser). Jauges très lentes. Aucune pénalité si on n'interagit pas. Le chat fait des sons/animations de joie à chaque interaction. |
| 4 | Éclater les ballons | github.com/Careless-Caramel/Balloon-Popping-Game | Ballons gros et lents qui traversent l'écran horizontalement. Pop = 1 tap. Son « pop » satisfaisant + confettis. Aucun malus si un ballon sort de l'écran. |
| 5 | Bubble shooter simplifié | github.com/rembound/Bubble-Shooter-HTML5 (⚠️ licence GPLv3 à vérifier) | Viser = tap direct sur la bulle/zone visée (pas de visée libre). Bulles très grosses, 2 couleurs max au début. Supprimer le plafond qui descend (pas de pression temporelle). Si la licence GPLv3 pose problème, réimplémente ce jeu maison en vanilla JS (match-3 de bulles) sous MIT. |

## 3. Architecture demandée
- Dossier games/ avec un sous-dossier par jeu : games/puzzle/, games/voiture/, games/chat/, games/ballons/, games/bubble/ — chacun autonome (index.html + assets locaux).
- Un wrapper commun (games/GameShell) utilisé par les 5 jeux : plein écran, bouton Accueil fixe ≥64 px en haut à gauche, orientation verrouillée, pas de scroll.
- Un écran/menu « Jeux » intégré à la navigation existante : 5 grosses icônes (🧩 🚗 🐱 🎈 🫧), chacune ≥ 1/3 de l'écran, label gros et court. Un tap ouvre le jeu en plein écran.
- Un fichier de configuration central games/config.js avec les constantes d'accessibilité : tailles de cibles, vitesses, nombre de couleurs, délais — pour tout régler sans toucher au code de chaque jeu.
- Sons générés via WebAudio API (oscillateurs simples), aucun fichier audio requis.

## 4. Fichiers à créer / modifier
- Créer : dossier games/ + 5 sous-dossiers + GameShell + menu Jeux + config.js + games/README.md (doc interne) + games/LICENCES.md (licences des repos + adaptations).
- Modifier : UNIQUEMENT le fichier de navigation/menu existant pour ajouter l'entrée « Jeux » (demande-moi avant si le moindre doute).
- Créer la branche feat/integrate-accessible-games.

## 5. Vérifications à faire et à me rapporter
1. L'app build/compile toujours, aucun fichier existant cassé.
2. Chaque jeu se lance depuis le menu Jeux ; le bouton Accueil ramène au menu depuis n'importe quel jeu.
3. Checklist accessibilité par jeu : 1 tap = 1 action ; cibles ≥72 px ; pas d'écran de défaite ; son à chaque action ; fonctionne hors-ligne.
4. Teste sur tablette (~1280×800) : tout utilisable d'une seule main.
5. Résume en final : stack détectée, fichiers créés/modifiés, licences trouvées, et les décisions prises à ma place (à lister).