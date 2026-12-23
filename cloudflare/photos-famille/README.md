# Photos des proches

La page que les proches ouvrent sur leur téléphone pour envoyer des photos à Manon. Elle tourne sur Cloudflare (un Worker et un espace de stockage R2). Le PC de Manon vient y chercher les photos et y renvoie « arrivée », « vue » et « cœur ».

```
téléphone  →  Cloudflare (R2)  →  PC de Manon (album « Reçues »)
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
5. Relancer l'app, ouvrir **Admin → Photos des proches**, créer un lien par personne et l'envoyer.

## Un seul PC à la fois

Une photo est donnée au premier PC qui la demande, et la liste des liens vit dans son `database.json`. Remplir `FAMILLE_URL` et `FAMILLE_CLE` sur **un seul PC** : celui de Manon. Pour essayer d'abord sur un autre PC, y mettre les deux lignes, puis les retirer avant de créer les vrais liens chez Manon.

## Bon à savoir

- Un lien est personnel : qui l'a peut envoyer des photos au nom de cette personne. « Changer le lien » ou « Couper » dans l'admin l'arrête au passage suivant du PC.
- 40 Mo par photo, 200 photos par jour et par personne.
- Les originaux restent dans R2 après l'arrivée. L'app garde une copie JPEG de 2560 px au plus, sans le lieu de prise de vue.
- « Retirer » dans l'admin efface la photo du PC et de Cloudflare.
- Les échecs sont notés dans `logs/courrier.log`. Sans internet, tout repart au retour du réseau.

## Modifier

- `src/app.js` : les adresses et les règles. `src/page.html` : la page du téléphone. `src/index.js` : l'assemblage.
- Tester : `node --test` ici, et `python -m pytest tests/test_courrier.py` à la racine.
- Essayer sans rien mettre en ligne : créer un fichier `.dev.vars` avec `PC_CLE=` et 32 caractères au moins, puis `npx wrangler@4 dev`. Mettre alors `FAMILLE_URL=http://localhost:8787` dans le `.env`.
