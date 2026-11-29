# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versions selon [SemVer](https://semver.org/lang/fr/).

## [Non publié]

### Corrigé

- La case « Simulation » pouvait contredire le minuteur en cours (préréglage, reprise) ; « Relancer le
  dernier » ignorait la case et la simulation activée en cours de route.
- `--dry-run` était ignoré sans le dire quand l'application était déjà ouverte.
- « Annuler et quitter » fermait sans prévenir si l'action venait de partir ou si l'annulation n'était pas
  enregistrée ; fermer pendant une action ne demandait rien.
- Une liste déroulante ouverte à l'échéance cassait le dialogue de grâce.
- `--grace` et `--no-sound` étaient perdus à la reprise.
- Le délai maximal des scripts est désormais réglable ; l'historique affiche le début et l'échéance.
- La case « Simulation » s'applique immédiatement au minuteur en cours.
- Le dialogue de délai de grâce reste utilisable même si une autre boîte de dialogue est ouverte.
- Interface moins gourmande : l'affichage n'est redessiné que lorsqu'il change.

### Ajouté

- Phase 7 (en cours) : construction des exécutables avec PyInstaller (`tools/build.py`).
- Phase 6 : préréglages, relance du dernier minuteur, instance unique, son au délai de grâce et thème
  clair / sombre.
- Phase 5 : ligne de commande (`start`, `resume`, `history`, `actions`) avec décompte dans le terminal,
  `Ctrl+C` pour annuler et codes de sortie ; un fichier de données corrompu est signalé à l'écran.
- Phase 4 : interface graphique (fenêtre principale, délai de grâce au premier plan, confirmation à la
  fermeture, reprise, historique, réglages) et option `--dry-run`.
- Phase 3 : réglages, état du minuteur actif et historique en fichiers JSON (écriture atomique, fichier
  corrompu mis de côté), journal avec rotation, contrôleur et reprise après fermeture.
- Phase 2 : backends Windows et Linux, exécuteurs de commandes (réel et simulation) et actions éteindre,
  redémarrer, veille, veille prolongée, verrouiller, fermer la session, script et notification.
- Phase 1 : analyse et formatage des durées (`1h30`, `45m`, `01:30:00`, `23:30`), horloge injectable et
  machine à états du minuteur (pause, modification, avertissements, délai de grâce, report, réveil après
  mise en veille).
- Phase 0 : cahier des charges, architecture, feuille de route, stratégie de test, prompt de développement.
- Squelette du paquet Python `minuteur` (point d'entrée `--version`) et test de fumée.
- Scripts d'exemple `examples/exemple.bat` et `examples/exemple.sh`.
