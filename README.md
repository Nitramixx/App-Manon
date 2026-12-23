# App Manon

Application web **locale** (mode kiosk) pour accompagner le quotidien et les jeux d’une enfant : calendrier illustré, histoires, écriture, memory, puzzle, musique, photos et vidéos. Le contenu familial est géré par les parents via un panneau d’administration discret.

L’audit éducatif (plaisir, formation, ordre de construction) est dans [docs/audit-educatif.md](docs/audit-educatif.md).

---

## Ambition

App Manon vise un usage **familial, hors cloud**, sur un PC ou une tablette Windows dédiée :

- **Routine du jour** — un calendrier simple et visuel pour comprendre la journée (matin → soir, événements, vacances).
- **Jeux éducatifs** — écrire des mots (MAJUSCULES, sans accents), retrouver des paires (memory), reconstituer des photos (puzzle).
- **Médias personnels** — histoires illustrées, playlists, albums photo/vidéo organisés par thèmes et tags.
- **Expérience enfant** — interface grande, pastel, navigation par tuiles ; pas de compte ni de connexion internet obligatoire.
- **Contrôle parental local** — l’admin alimente les médias et le planning ; l’enfant ne voit que les activités.

Principes techniques retenus :

1. **Backend 100 % Python** — toute la logique CRUD passe par Flask / Python, jamais par du JS métier.
2. **UI via Flask + Jinja2** — `base.html` + templates enfants.
3. **Données locales** — un fichier `database.json` + dossiers médias sous `static/`.
4. **Lancement kiosk Windows** — Chrome plein écran, puis déconnexion de session à la fermeture.

---

## Architecture

```
┌─────────────────────┐
│  Chrome (kiosk)     │  http://127.0.0.1:5000
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│  Flask (app.py)     │  pages SSR + APIs JSON admin / jeux
│  + Jinja templates  │
└──────────┬──────────┘
           │
     ┌─────┴──────┐
     ▼            ▼
database.json   static/  (photos, videos, music, uploads, inbox_*)
     ▲
media_manager.py  (helpers CRUD / inbox — usage partiel)
```

| Couche | Rôle |
|--------|------|
| **`App Manon.bat`** | Vérifie/installe Python, installe Flask/Pillow/Werkzeug, démarre le serveur, ouvre Chrome en kiosk, tue Python et force un logoff Windows à la sortie. |
| **`app.py`** | Monolithe Flask : routes pages enfant, admin, planning, jeux, APIs AJAX, découpe puzzle (Pillow). |
| **`media_manager.py`** | Chargement/réparation du JSON, tags, scan inbox, ajout médias / histoires / mots. |
| **`templates/`** | UI Jinja (accueil, 8 activités, admin). |
| **`static/`** | CSS, JS admin, icônes, médias (hors git). |
| **`database.json`** | Source de vérité (gitignoré) — médias, tags, thèmes, planning, configs memory/puzzle. |

### Modèle de données (`database.json`)

| Clé | Contenu |
|-----|---------|
| `music`, `video`, `photo` | Entrées `{id, path, tags, date, title…}` |
| `story` | Histoires à chapitres (images + tags) |
| `writing_words` | Mots à recopier + tags |
| `available_tags` | Tags par catégorie |
| `*_themes` | Thèmes (image de couverture, musique éventuelle) |
| `planning_routine`, `planning_weekly`, `planning_events`, `planning_holidays` | Emploi du temps |
| `planning_log` | Validations du jour |
| `memory_config`, `puzzle_config` | Paramètres des jeux (`puzzle_config.level` : niveau adaptatif 3 à 6, `locked`) |
| `weekly_report` | Rapport hebdomadaire : `last_sent` (date du dernier envoi), `niveaux` (pour montrer l’évolution) |

Pas de base relationnelle active côté app (un `instance/database.db` SQLite existe mais n’est pas branché sur `app.py`). Pas d’auth serveur : l’admin s’ouvre via **Ctrl+Shift+clic** sur le titre « BONJOUR MANON ! ».

---

## Ce qui existe déjà

### Accueil enfant (`/`)

Trois portes et un bandeau (logique dans `services/parcours.py`) :

- **Jeux** (`/jeux/jouer`) : relance directement le dernier jeu joué (`dernier_jeu` dans `database.json`, Ballons par défaut). Dans chaque jeu, la maison ramène à l'accueil et 🎮 ouvre le menu des jeux (`/jeux`, 8 places fixes). En fin de partie : « Encore » ou « Autre jeu ».
- **École** (`/ecole`) : Écriture ou Compter. Après 5 mots ou une séance de Compter : « Encore » ou l'autre activité.
- **Regarder** (`/regarder`) : Musique, Photo, Vidéo, Histoire.
- **Bandeau calendrier** : « maintenant / ensuite » d'après l'heure. Une activité reste « maintenant » jusqu'à la suivante, sa validation, ou 3 h ; sinon « Temps libre ».

### Activités

| Activité | Routes principales | État |
|----------|-------------------|------|
| **Calendrier** | `/planning`, validation POST | EDT jour/semaine, validation de tâches, options illustrées |
| **Histoires** | `/story_menu` → tag → `/story/<id>` | Thèmes, lecture par chapitres, mots remplacés par icônes |
| **Écriture** | `/writing`, `/writing/game/<cat>` | Recopie de mots + image/musique de thème, feedback lettre à lettre |
| **Compter** | `/compter` | « Qui a faim ? ». Séance de 5 essais : regarde, répète après moi, donne-moi (elle décide seule et touche le personnage pour finir), montre-moi, donne-moi. Nombre suivant : 3 « donne-moi » justes du premier coup sur 4, sur 2 jours (`services/compter.py`). Micro facultatif : `static/js/ecoute.js` détecte seulement qu'elle a parlé, rien n'est enregistré ; à autoriser une fois par PC dans `/admin/compter` |
| **Memory** | `/memory`, `/memory/play/<tag>` | 1 ou 2 joueurs sur photos taguées |
| **Puzzle** | `/puzzle`, `/puzzle/play/<id>` | Découpe d’images (Pillow), difficulté configurable |
| **Musique** | `/music`, `/music/playlist/<tag>` | Radio aléatoire et playlists par thème. La musique continue dans le reste de l'appli : `/` ouvre un cadre qui ne se recharge jamais (`static/js/cadre.js`) et affiche les pages dans une iframe. Bouton 🎵 en haut à droite pour mettre en pause. Pendant la musique, les bruitages et félicitations se taisent ; les consignes restent. Nouveau jeu : charger `son.js` avant `voix.js`, et tester `ManonSon.silence()` avant un bruitage. Page avec son propre son : `{% block musique %}pause{% endblock %}` |
| **Photos** | `/photos`, `/photos/tag/<tag>` | Albums + diaporama automatique |
| **Vidéos** | `/videos`, `/videos/tag/<tag>` | Menus albums + lecteur |

### Administration

Accessible depuis l’accueil (Ctrl+Shift+clic) :

- Import inbox + tags pour musiques, vidéos, photos  
- Thèmes, histoires, mots d’écriture  
- Planning (routine, hebdo, événements, vacances)  
- Config memory & puzzle  

APIs associées : scan inbox, CRUD médias/tags/mots/thèmes/histoires, sauvegardes planning, etc.

### Lancement

```bat
App Manon.bat
```

Ou manuellement :

```bash
pip install Flask Pillow Werkzeug
python app.py
```

Puis ouvrir `http://127.0.0.1:5000` (port défini dans `app.py`).

### Courrier des proches

Chaque proche a un lien personnel (Admin → Courrier des proches) et envoie photos, vidéos et messages vocaux depuis son téléphone, sans compte. Ils passent par Cloudflare (`cloudflare/photos-famille`, avec les étapes de mise en ligne), puis `services/courrier.py` les récupère toutes les minutes. Photos et vidéos vont dans l'album « Reçues », les vocaux dans `static/audio/courrier`. `services/conversion.py` convertit vidéos et vocaux avec ffmpeg (module `imageio-ffmpeg`) ; une vidéo peut prendre plusieurs minutes et se prépare à part. Sur l'accueil et Ma famille, le visage de la personne arrive dans une bulle avec une enveloppe ; Manon ouvre l'envoi en grand et peut donner un cœur, qui s'affiche sur le téléphone du proche. Un vocal déjà écouté se réécoute dans Ma famille : toucher le visage dit le prénom, puis le dernier message. Depuis son lien, un proche peut aussi prêter sa voix à l'app : les phrases de `data/phrases_famille.json` (liste partagée avec la page Cloudflare, à remettre en ligne si elle change), rangées avec les vocaux de Personnes. `/api/voix` les donne dans `famille` et `ManonVoix` les joue avant la voix du catalogue ; Compter ne prend un proche que si sa série est complète. La photo de profil choisie sur le téléphone (`courrier.visages`) passe avant les photos de l'album dans les bulles. L'expéditeur est dans `envoi.de`, jamais dans `personnes`, qui dit qui est sur la photo. À activer sur un seul PC, avec `FAMILLE_URL` et `FAMILLE_CLE` dans le `.env`.

Une route qui fait `load_data()` puis `save_data()` doit porter `@exclusif` (`services/storage.py`), sinon elle peut effacer une photo qui arrive au même moment.

### Installer en cachette, puis dévoiler

Pour préparer une nouvelle version sur le PC de Manon sans qu'elle voie de changement. Ne pas faire `git pull` dans le dossier qu'elle utilise : son lanceur recharge le code tout seul.

1. À côté de son dossier : `git clone https://github.com/Nitramixx/App-Manon.git App-Manon-Noel`.
2. Lancer `Lancer-Manon-Martin.bat` dans ce nouveau dossier. Il s'ouvre sur le port 5001, celui de Manon reste sur 5000. La page Admin → Dévoiler la mise à jour copie ses données (photos, voix, réglages) ; musiques et vidéos sont liées, sans reprendre de place.
3. Préparer ce qu'on veut dans l'Admin. Les essais dans les jeux ne sont pas enregistrés (`ROUTES_DE_MANON` dans `blueprints/devoilement.py`), le rapport ne part pas, et les envois des proches arrivent sans s'annoncer. Un envoi ouvert ici n'a plus sa bulle, mais il reste nouveau pour Manon et pour le proche. Un `git pull` dans ce dossier est sans risque.
4. Le jour J, appuyer sur « Mettre à jour l'app de Manon ». Les lanceurs de l'ancien dossier ouvrent alors la nouvelle version. À son premier démarrage, elle reprend ce que Manon a fait entre-temps dans l'ancienne (niveaux, records, calendrier, journal) ; ce que Martin a préparé n'est pas écrasé.

Le même écran permet de revenir à l'ancienne version. Si la nouvelle ne démarre pas, l'ancien lanceur ouvre l'ancienne. Garder l'ancien dossier : le lanceur de Manon s'y trouve. L'état est dans `devoilement/` (hors git), le code dans `services/devoilement.py`.

### Rapport hebdomadaire par e-mail

Au démarrage (dans un thread, sans retarder le lancement), si le dernier envoi date de plus de 7 jours, l’app envoie à Martin un résumé de la semaine : temps par activité (estimé à partir des clics, session coupée après 5 min sans clic), jours d’utilisation, activités préférées, niveaux (palier Écriture, Compter, Puzzle, record Ballons) et signaux de blocage. Aucune pièce jointe, aucun appel à une IA. Aperçu et bouton « Envoyer le rapport maintenant » dans `/admin/rapport`. Les échecs sont notés dans `logs/rapport.log` et l’envoi est retenté au démarrage suivant.

Variables à mettre dans le `.env` du PC de Manon (voir `.env.example`) :

| Variable | Contenu |
|----------|---------|
| `REPORT_SMTP_USER` | Adresse Gmail dédiée qui envoie le rapport |
| `REPORT_SMTP_PASSWORD` | Mot de passe d’application Google de cette adresse (validation en 2 étapes obligatoire) |
| `REPORT_TO` | Destinataire(s), séparés par des virgules |

Envoi par `smtp.gmail.com:587` (STARTTLS), avec `smtplib` de Python : aucune dépendance en plus.

> Le dépôt est fourni **sans données** (`database.json` et médias sont gitignorés). Il faut un `database.json` minimal (ou une sauvegarde locale) pour démarrer sans erreur au premier `load_data()`.

---

## Structure du dépôt

```
App-Manon/
├── app.py                  # Application Flask
├── media_manager.py        # Helpers JSON / inbox
├── App Manon.bat           # Lanceur kiosk Windows
├── Instruction Gemini.txt  # Brief produit / backlog
├── python_installer.exe    # Installateur Python embarqué
├── database.json           # (local, non versionné)
├── docs/
│   └── audit-educatif.md   # Audit pédagogique (déc. 2026)
├── instance/               # SQLite vestigial
├── static/
│   ├── css/style.css
│   ├── js/                 # admin.js, script.js (legacy)
│   └── … médias / uploads (non versionnés)
└── templates/              # 24 templates enfant + admin
```

---

## Pistes déjà identifiées (backlog)

Issues produit notées dans `Instruction Gemini.txt` — pas toutes implémentées :

- Navigation retour plus systématique  
- Planning : photos/GIF aléatoires + miniatures des faits déjà validés  
- Écriture : 3 niveaux (lettre / dictée / feedback fin de mot) + **aide sonore**  
- Memory : animation « Bravo » plein écran, proposition de retour au menu après 3 parties  
- Puzzle : lancement aléatoire par album  
- Musique : albums = GIFs rotatifs, sidebar retravaillée  
- Photo/vidéo : diaporama + dossier aléatoire (partiellement en place)  

Dettes techniques connues : chemins inbox parfois divergents entre `app.py` et `media_manager.py`, template `error.html` référencé mais absent, `script.js` legacy, absence de `requirements.txt` / tests / Docker.

---

## Stack

| Élément | Choix |
|---------|--------|
| Langage | Python 3 |
| Framework | Flask + Jinja2 |
| Images | Pillow |
| Front | HTML / CSS (Lato, pastels) / JS léger |
| Persistance | JSON + fichiers locaux |
| Cible | Windows, Chrome kiosk |

---

## Licence / usage

Projet personnel / familial. Contenu médias et `database.json` restent hors dépôt volontairement.
