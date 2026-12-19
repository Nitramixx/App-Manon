# Feedback du 15 décembre 2026

Retours de Martin après la nuit du 13. Ce fichier garde tout. Le détail de mise en œuvre est en bas, par round.

Décision à part : pas d'hébergement. Les voix de la famille arrivent par WhatsApp (un vocal par phrase, dans l'ordre, le premier dit le prénom). On convertit en wav sur le PC au moment de les ranger. Pas de formulaire en ligne.

## À faire

### Maison

L'icône dépasse du cercle rose-bleu en haut à gauche. Le cercle ne sert à rien. Garder l'image, même place, même taille, sans disque.

### Menu

« Que veux-tu faire aujourd'hui ? » reste à l'ouverture. Au survol d'une tuile, dire le nom de l'activité (Calendrier, Histoire, Écriture, Compter, Memory, Musique, Photo, Vidéo, Jeux). Au doigt, le premier appui dit le nom, le second ouvre la page.

### Calendrier

Chaque validation recharge la page : la semaine se redessine et la voix redit « Le calendrier ! ». Dire « Le calendrier ! » seulement à la première ouverture de la séance. Ensuite, montrer l'activité suivante et dire cette activité.

### Compter

- La barre du haut est vide (pas de titre) et la maison flotte à côté. Même barre que le reste, avec « COMPTER ».
- Sur le choix des objets : « Avec quoi veux-tu compter aujourd'hui ? » à la place de « On compte ! ».
- Compter ensemble : « Répète après moi. » À chaque objet posé, redire le nombre (« Un », « Deux »). À la fin : « C'est bien, il y en a deux. Bravo Manon ! »
- « Donne-moi deux » : compter avec elle pendant qu'elle donne, de la même façon. Le pouce dit « Bravo Manon ! », puis « C'est bien, il y en a deux. »
- Une félicitation à chaque essai réussi, y compris avec de l'aide.
- Le clip « Bravo ! » existe déjà et n'est pas joué.

### Ballons, le jeu actuel

- Remplacer « Attention ! » par « Attention, les ballons touchent le plafond. Éclate les ballons ! »
- Tous les dix ballons : « Bravo Manon, continue comme ça. »
- À la troisième vie perdue, le score revient à zéro. Les cœurs reviennent, la partie ralentit. Le record reste côté admin.

### Ballons éducatifs

Plus tard, quand on fera les ballons avec des visages. Bonne personne : « Merci ». Mauvaise personne : « Aïe » (pas « Oui », qui sonne comme un encouragement). Le repérage des photos par prénom existe déjà, le jeu ne s'en sert pas.

### Voiture

- Rappeler « Utilise les flèches pour tourner », régulièrement, et tout de suite quand elle est arrêtée devant un obstacle.
- Trou : en passant de l'autre côté des colonnes, la voiture continue à pleine vitesse hors de la route. Hors piste, elle doit vraiment ralentir, et ne pas pouvoir contourner les colonnes pour filer dans l'herbe.
- Remettre quelques autres voitures, lentes, comme dans le jeu d'origine. Elles ont été coupées (`totalCars = 0`).

### Voix de la famille et profils

Plus tard, pas dans les petits correctifs.

Aujourd'hui une seule voix est active, et un prénom n'est qu'un texte sur une photo. Le profil visé : une personne, ses photos, ses prises.

Lecture prévue :

- Encouragements et accueil : une voix au hasard parmi ceux qui ont enregistré la phrase.
- Une séance de comptage garde la même voix du début à la fin.
- Sur une photo à une seule personne, c'est sa voix qui dit le prénom, si on l'a.

Phrases à leur faire dire (liste courte, pas les lettres ni les mots d'écriture) :

- C'est [prénom].
- Bravo Manon !
- Bravo Manon, continue comme ça.
- Que veux-tu faire aujourd'hui ?
- Avec quoi veux-tu compter aujourd'hui ?
- Répète après moi.
- Un, deux, trois, quatre, cinq.
- Donne-moi un … donne-moi cinq.
- C'est bien, il y en a un … il y en a cinq.
- Attention, les ballons touchent le plafond. Éclate les ballons !
- Merci.
- Calendrier, Histoire, Écriture, Compter, Memory, Musique, Photo, Vidéo, Jeux.

## Rounds

| Round | Contenu | État |
|---|---|---|
| 1 | Admin : une seule barre, mêmes pages, deux usages de la voix expliqués au même endroit, page Personnes visible, Bulles ne s'appelle plus « Configurer les Jeux », le planning ne s'appelle plus OnigiriX | fait |
| 2 | Maison sans cercle, nom dit au survol (au doigt : premier appui dit, second ouvre), calendrier dit une fois puis l'activité, barre et phrases de Compter, ballons (consigne, bravo tous les dix, score à zéro), voiture (flèches, hors-piste, autres voitures), classement des photos par glisser avec tolérance sur les prénoms | fait |
| 3 | Import des vocaux WhatsApp, profils par personne, ballons éducatifs | à faire |
