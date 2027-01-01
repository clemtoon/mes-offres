# Suivi des offres Vinted

Les cartes Pokémon sur lesquelles j'ai fait une offre, pour les relancer plus tard.

- `offres.chiffre` : les offres, chiffrées (AES-256, clé tirée du mot de passe par PBKDF2). Sans le mot de passe, rien n'est lisible ni récupérable. Dedans, `le` est la date du dernier mail Vinted pris en compte ; chaque offre porte l'identifiant du mail Gmail d'où elle vient.
- `sync.py` : lit les mails Vinted dans Gmail (lecture seule, corbeille comprise) et met à jour `offres.chiffre`, liens et photos des annonces compris. Un message d'un vendeur crée aussi une offre, à compléter. Il teste aussi l'adresse de 8 annonces en cours par jour, les plus suspectes d'abord, marque celles qui n'existent plus (`disparue`) et relève le prix affiché des autres. Il lui faut `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `MOT_DE_PASSE` et le paquet `cryptography`.
- `.github/workflows/sync.yml` : lance `sync.py` jusqu'à quatre fois par heure (GitHub en saute beaucoup) et enregistre le résultat. Les trois valeurs sont dans les secrets du dépôt. Lancement manuel depuis l'onglet Actions.
- `test_sync.py` : `python3 test_sync.py`, sans réseau.
- `docs/` : la page pour téléphone, interface reprise de `listing-cartes`. Elle lit et modifie `offres.chiffre` avec le mot de passe, et une clé GitHub pour les modifications ; les deux restent sur le téléphone.
- `test_page.js` : `node test_page.js`, avec Playwright et un faux GitHub.

`ignorees` : les annonces supprimées du suivi, une contre-offre ne les fait pas revenir. Dans les données aussi, `ventes` liste mes propres annonces : Vinted envoie le même mail quand un acheteur m'y fait une offre, le script les ignore.

Ce dépôt est public (GitHub Pages gratuit) : ne jamais y mettre d'offre en clair, d'adresse mail, de clé ni de mot de passe.
