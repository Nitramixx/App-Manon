# Courrier des proches

La page que les proches ouvrent sur leur téléphone pour envoyer des photos, des vidéos et des vocaux à Manon. Elle tourne sur Cloudflare (un Worker et un espace de stockage R2). Le PC de Manon vient y chercher les envois et y renvoie « arrivé », « vu » et « cœur ».

```
téléphone  →  Cloudflare (R2)  →  PC de Manon
           ←  vue, cœur        ←
```

## Mettre en ligne (une seule fois)

Il faut [Node.js](https://nodejs.org) 22 ou plus et le compte Cloudflare.

1. Sur dash.cloudflare.com, ouvrir **R2** et accepter l'abonnement. L'offre gratuite couvre 10 Go ; au-delà, c'est facturé.
2. Dans un terminal, depuis ce dossier :

   ```
   npx wrangler@4 login
   npx wrangler@4 r2 bucket create photos-manon
   npx wrangler@4 deploy
   ```

   La dernière commande affiche l'adresse de la page, du type `https://photos-manon.<compte>.workers.dev`.
3. Fabriquer une clé et la donner à Cloudflare (la coller quand la commande la demande) :

   ```
   py -3 -c "import secrets; print(secrets.token_urlsafe(32))"
   npx wrangler@4 secret put PC_CLE
   ```
4. Dans le `.env` du PC, à côté de `app.py` :

   ```
   FAMILLE_URL=https://photos-manon.<compte>.workers.dev
   FAMILLE_CLE=<la même clé>
   ```
5. Relancer l'app, ouvrir **Admin → Courrier des proches**, créer un lien par personne et l'envoyer.

## Mettre à jour

Relancer d'abord l'app, puis, depuis ce dossier : `npx wrangler@4 deploy`. Les liens et la clé ne changent pas.

## Un seul PC à la fois

Un envoi est donné au premier PC qui le demande, et la liste des liens vit dans son `database.json`. Remplir `FAMILLE_URL` et `FAMILLE_CLE` sur **un seul PC** : celui de Manon. Pour essayer d'abord sur un autre PC, y mettre les deux lignes, puis les retirer avant de créer les vrais liens chez Manon.

## Bon à savoir

- Un lien est personnel : qui l'a peut envoyer au nom de cette personne. « Changer le lien » ou « Couper » dans l'admin l'arrête au passage suivant du PC.
- Un téléphone retient les liens qu'il a ouverts : à plusieurs (un parent et son enfant), on choisit son prénom en haut de la page. Sur iPhone, l'icône de l'écran d'accueil ne voit pas les liens ouverts ensuite dans Safari : il faut les coller dans « + ».
- Sur un téléphone, la page propose de s'ajouter à l'écran d'accueil, une fois par jour au plus, jusqu'à « Ne plus me demander ». Le mode d'emploi reste accessible en bas de page.
- Photo de profil : chacun la choisit et la cadre en haut de la page. Elle remplace la photo de l'album dans les bulles ; la retirer se fait dans Admin → Courrier des proches.
- Voix de l'app : les phrases à enregistrer viennent de `data/phrases_famille.json`, à la racine du dépôt. Si cette liste change, relancer `deploy`. Une phrase refaite remplace l'ancienne ; 10 secondes et 3 Mo au plus par phrase.
- Par envoi : 40 Mo pour une photo, 20 Mo et 5 minutes pour un vocal enregistré sur la page, 500 Mo pour une vidéo. Par jour et par personne : 200 envois, dont 10 vidéos.
- Les photos et vocaux d'origine restent dans R2 après l'arrivée. Une vidéo y est effacée une fois chez Manon, pour rester dans les 10 Go gratuits : **la seule copie est alors celle du PC**, en 1920 px au plus.
- Une vidéo abandonnée en route est effacée par Cloudflare au bout de 7 jours.
- Le lieu de prise de vue est retiré des copies de l'app.
- « Retirer » dans l'admin efface l'envoi du PC et de Cloudflare.
- Les échecs sont notés dans `logs/courrier.log`. Sans internet, tout repart au retour du réseau.

## Modifier

- `src/app.js` : les adresses et les règles. `src/page.html` : la page du téléphone. `src/index.js` : l'assemblage.
- Tester : `node --test` ici, et `python -m pytest tests/test_courrier.py` à la racine.
- Essayer sans rien mettre en ligne : créer un fichier `.dev.vars` avec `PC_CLE=` et 32 caractères au moins, puis `npx wrangler@4 dev`. Mettre alors `FAMILLE_URL=http://localhost:8787` dans le `.env`.
