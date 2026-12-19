# Audit éducatif de l'app Manon

Revue du 12 décembre 2026. Les notes jugent le code tel qu'il est, pas des mesures d'usage.

Manon a 18 ans, un syndrome de Sotos, un handicap intellectuel sévère, une mobilité ordinaire. La parole expressive est lente. Le raisonnement sur les quantités et le graphisme sont les points faibles. Les appuis sont la langue entendue et la reconnaissance des images familières.

L'adresse reste celle d'une jeune adulte. Le soutien suit son niveau de traitement : une consigne courte, dite avant l'image, un geste large, une réussite visible. Le journal et les paliers, côté parents, gardent la mesure. Elle ne voit ni note, ni record, ni palier.

## En bref

| Repère | Constat |
|--------|---------|
| 13 | Écrans qu'elle peut ouvrir |
| 1 | Atelier abouti : l'écriture |
| 5 | Écrans à reprendre (calendrier, histoire, memory, puzzle, bulles) |
| 1 | À sortir du menu : les cartes |
| 1 | Compter : moteur écrit, écran non branché |

Le kiosque fermé est la bonne maison : hors ligne, sans compte, nourri par les photos, les voix et les chansons de la famille. Ce qui manque, c'est le couloir entre les pièces. Aujourd'hui chaque activité est une salle dont on ressort au menu. Le plaisir de se perdre demande qu'une chose en amène une autre, du même thème, sans décision à chaque seuil.

## Trois portes à l'accueil

Huit tuiles demandent une décision avant le plaisir. Avec une mémoire de travail courte, le menu est déjà un exercice. Trois portes laissent la flânerie, le repère du jour, et le choix explicite.

| Porte | Ce qu'elle ouvre | Rôle |
|-------|------------------|------|
| On se promène | Un thème familial enchaîne une chanson, trois photos nommées, une phrase dite, puis un petit jeu. Deux suites : Encore, ou Autre chose. | Flâner |
| Aujourd'hui | Une image pleine : maintenant. Une image : ensuite. La voix dit la consigne. Un seul bouton Fait. | Se repérer |
| Je choisis | Le catalogue actuel, réservé au moment où elle veut une activité précise. | Décider |

## Plaisir de flâner et pouvoir formateur

Notes de 1 à 5. Le confort est à 4. Compter n'est pas dans ce tableau comparatif des écrans ouverts : la page n'existe pas encore.

La musique, les photos, les vidéos, la voiture, le chat et les ballons donnent le plaisir. L'écriture est le seul endroit où le plaisir et l'apprentissage se rencontrent. Les quantités, sa faiblesse principale, n'ont aucun écran.

| Activité | Flâner /5 | Former /5 | Suite | Constat |
|----------|-----------|-----------|-------|---------|
| Calendrier | 2 | 3 | Reprendre | Une tâche à la fois, parfois dite à voix haute. La semaine, les miniatures de 30 px et les choix de 100 px demandent une lecture trop fine. |
| Histoire | 2 | 3 | Reprendre | Page de texte, image réduite à une colonne étroite. Un mot illustré ouvre une recopie au clavier. |
| Écriture | 3 | 5 | Garder | Voix d'abord, grandes tuiles, aide après deux essais, palier silencieux, mot suivant tout seul. Modèle à étendre. |
| Memory | 3 | 2 | Reprendre | Le retournement plaît. Six paires, un point d'interrogation, aucun son, et la paire ratée se referme au bout d'une seconde et demie. |
| Musique | 5 | 1 | Garder | Le titre suivant part seul. Le nom affiché est souvent celui du fichier, et rien du même thème ne suit. |
| Photo | 4 | 2 | Garder | Le diaporama avance sans effort, puis s'arrête sur FIN. Les personnes ne sont pas nommées. |
| Vidéo | 4 | 1 | Garder | Bon sas de plaisir et de régulation. On choisit un album, on regarde, on revient au menu. |
| Puzzle | 2 | 1 | Reprendre | Les pièces partent mélangées. Glisser ou échanger deux cases demande l'espace et le geste fin. |
| Voiture | 4 | 1 | Garder | Deux gros boutons, la route continue. Le record affiché transforme la balade en performance. |
| Chat | 4 | 2 | Garder | Quatre gros soins, le chat ne meurt pas. Les jauges qui descendent peuvent se lire comme un reproche. |
| Ballons | 5 | 1 | Garder | Un tap, un son, aucun malus si le ballon sort. Le score et le record n'apportent rien à Manon. |
| Bulles | 2 | 2 | Reprendre | La visée, l'accélération et une fin de partie, même douce, remettent de la pression et de la règle. |
| Cartes | 1 | 1 | Sortir | Cinquante-deux cartes, couleurs, suites. Exercice de nombre et de règle, à sortir du menu. |
| Compter | 3 | 5 | Déjà écrit | Moteur et blueprint écrits, non enregistrés dans `app.py`, sans template. Objets identiques, voix avant l'image, de 1 à 5, séance de 4 essais qui finit sur une révision réussie. |

## Ce que le profil a à développer

| Facette | Pourquoi, pour elle | Dans l'app aujourd'hui | Prochaine marche |
|---------|---------------------|------------------------|------------------|
| Choisir et flâner | À 18 ans, le loisir qu'on poursuit compte autant que l'exercice. L'agentivité se construit en suivant une envie, pas en cochant une leçon. | Huit tuiles, puis un menu de thème, puis une activité fermée. | La porte On se promène, avec Encore et Autre chose toujours visibles. |
| Tenir son attention | La mémoire de travail est courte. La distractibilité est fréquente dans le Sotos. Une séance tient dans quelques essais. | L'écriture enchaîne bien un mot. Le memory à six paires sature. | Quatre essais, et le dernier est une révision déjà connue. C'est déjà la règle de Compter. |
| Comprendre ce qu'on lui dit | La langue entendue est un appui. Une phrase courte, dite avant de montrer, entre mieux qu'un texte affiché. | Abouti dans l'écriture et les voix. Absent des histoires, des photos et du calendrier quand il n'y a pas de fichier audio. | La même règle partout : la voix parle, puis l'image arrive. |
| Se faire comprendre | La parole expressive est lente. Lui demander de dire ou d'écrire vite un chiffre la met dehors de sa zone de réussite. | Aucun tableau pour montrer une envie, un stop, un encore. | Je montre : émotions, oui, non, encore, stop, sur de grandes photos. |
| Lettres et mots | L'entrée dans l'écrit passe par le son entendu et l'image du mot, avec un modèle qui s'efface très lentement. | Paliers 1a à 3a, de la copie guidée jusqu'au mot dicté. C'est le cœur solide. | Garder tel quel. Retirer la recopie clavier cachée dans les histoires. |
| Quantités | Faiblesse marquée. Le nombre se construit avec des objets identiques, toujours visibles, et le geste « donne-moi », bien avant le chiffre écrit. | Le moteur existe (voir, compter, donner, sonder, plafond à 5). La page n'est pas reliée à l'application. | Brancher Compter. Rester à 5 tant que « donne-moi » n'est pas stable. |
| Reconnaître les siens | Les visages et les objets familiers sont un appui. Nommer la personne au moment du regard fixe le mot dans la mémoire. | Albums et memory montrent les photos. Personne ne dit le prénom. | Album parlé : un tap, « C'est Papa. » |
| Se repérer dans la journée | La semaine, l'heure écrite et le mois sont abstraits. Maintenant et ensuite, en images, sont utilisables. | Barre des sept jours et miniatures des tâches déjà faites. | Un écran, deux images, un bouton Fait. La semaine reste dans l'admin. |
| Enchaîner deux gestes | Le séquençage se travaille sur deux étapes de la vraie journée, pas sur un puzzle. | Le calendrier valide une tâche, parfois avec un choix illustré. | D'abord / ensuite, deux images, dans Aujourd'hui. |
| Rester en confiance | L'anxiété est fréquente. Un écran de fin, un record à battre, une jauge qui tombe se lisent comme un reproche. | Plusieurs jeux évitent la défaite. Les records restent affichés. Le chat a des jauges qui descendent. | Son et animation à chaque geste réussi. Les records vivent dans le journal parent. |
| Être en lien | Prendre soin, reconnaître qui est là, suivre une petite histoire : le social concret, sans règle de tour imposée. | Le chat est une bonne porte. Le memory à deux joueurs change de tour sur une erreur, ce qui punit sans partenaire réel. | Histoires en deux images : qui est là, que se passe-t-il. Memory à un joueur. |
| Ranger le monde | Mettre ensemble ce qui va ensemble construit le sens des mots, à partir des photos qu'elle connaît déjà. | Les tags existent pour les parents. Elle ne joue pas avec. | Lequel va avec : trois grandes images, une consigne dite. |
| Sentir que son geste change quelque chose | La causalité simple est un plaisir en soi, et une base pour la suite (compter ce qu'on a fait éclater, par exemple). | Ballons, voiture et chat le font déjà, chacun dans son silo. | Un bac à boutons, puis une promenade qui relie le geste à un mot ou à une quantité. |
| Habiter son âge | Les supports sont simples. La matière, elle, est la sienne : sa famille, sa voix, ses chansons, ses choix gardés. | Les contenus familiaux sont justes. Des écrans restent ceux d'un exercice scolaire (puzzle mélangé, cartes, FIN). | Une boîte Manon aime : ce qu'elle a rejoué, pour y retourner comme dans un historique. |

## Dans quel ordre construire

P0 retire ce qui met en échec ou branche ce qui est déjà écrit. P1 crée la flânerie et les deux repères du quotidien. P2 élargit la personnalité au-delà du loisir et des lettres.

| Ordre | Chantier | Ce que ça change |
|-------|----------|------------------|
| P0 | Brancher Compter | Le moteur (`services/compter.py`) et le blueprint existent. Ils ne sont pas enregistrés dans `app.py`, et le template d'écran manque. C'est le trou sur sa faiblesse principale. |
| P0 | Sortir Cartes du menu | Couleurs, suites et cinquante-deux cartes. Le geste et la règle sont à l'opposé du profil. |
| P0 | Refaire le puzzle en pièces déjà à côté | Grille 3×2 maximum, pas de rotation, l'image familière, la pièce accroche dès qu'elle est près de sa case. Un tap suffit. |
| P0 | Retirer la recopie clavier des histoires | Le mot illustré se touche pour être entendu. Il ne se tape pas. |
| P0 | Cacher records, scores et jauges qui descendent | Voiture, ballons, bulles, chat. Figer la vitesse des bulles et laisser la partie continuer. Le journal parent conserve les traces. |
| P0 | Un bouton maison de 72 px partout | Les jeux l'ont. La barre commune de l'app est à 40 px. La sortie reste trouvable d'une main. |
| P1 | La promenade par thème | Chanson, trois photos nommées, une phrase, puis ballons ou un mot très aidé. Encore reste dans le thème. Autre chose change de thème. |
| P1 | L'accueil à trois portes | On se promène, Aujourd'hui, Je choisis. Le catalogue complet devient la troisième porte. |
| P1 | Aujourd'hui : maintenant, ensuite | Deux images pleines, la voix, un bouton Fait. Les choix, quand il y en a, sont des photos larges. |
| P1 | Histoire : une image, une phrase dite | Suite est un gros bouton. La phrase est dite. L'icône dans la phrase se touche pour réentendre le mot. |
| P1 | Memory de reconnaissance | Deux ou trois paires. Les cartes sont montrées d'abord. Le prénom est dit. Un son marque la paire. La partie continue. |
| P2 | Album parlé | Tap sur un visage connu, le prénom est dit, l'image reste. |
| P2 | Je montre | Grand tableau d'envies et d'émotions. Aucune vitesse, aucune correction. |
| P2 | Lequel va avec | Trois photos familières, une consigne dite. Catégories de la vie réelle. |
| P2 | Coin calme | Une respiration en grande image, une musique qu'elle a déjà aimée, un bouton pour rester ou partir. |
| P2 | Bac à boutons | De gros boutons qui font lumière, son, animal. Le plaisir de cliquer, sans but imposé. |
| P2 | Manon aime | Les thèmes et les chansons qu'elle relance. Une mémoire à elle, qu'elle peut rouvrir. |

## Règles à tenir dans chaque nouvel écran

Déjà vraies dans l'écriture, à généraliser.

| Règle | Ce qu'elle protège |
|-------|--------------------|
| La voix parle avant que l'image arrive | L'attention auditive, qui est un appui, prépare le regard au lieu de le concurrencer. |
| Un seul tap sur une cible d'au moins 72 px | Le geste large. Le glisser précis, le double tap et le clavier restent en dehors. |
| L'erreur déclenche une aide, jamais un écran d'échec | Après deux essais à côté, la bonne tuile se montre. Le palier descend en silence, côté parents. |
| L'apprentissage se termine sur une réussite | Quatre essais, le dernier sur quelque chose déjà connu. Le loisir, lui, n'a pas de fin : Encore est toujours là. |
| On reconnaît, on ne rappelle pas de mémoire | Montrer, nommer, choisir entre deux ou trois. Le souvenir libre et le chiffre écrit attendent. |
| Les objets d'un même compte sont identiques | Cinq ballons pareils, ou cinq fois la même photo. Le mélange de formes brouille la quantité. |
| Le renforcement est immédiat et sensoriel | Son, mouvement, puis on continue. Le record et la note restent dans le journal. |
| Une sortie grande est toujours visible | Maison, Encore, Autre chose. La flânerie est un choix qu'elle peut quitter. |
