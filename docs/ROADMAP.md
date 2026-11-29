# Feuille de route — Minuteur

Chaque phase se termine par : tests verts sur Windows **et** Linux (WSL), documentation à jour, entrée dans
`CHANGELOG.md`, case cochée ici, commit(s) et push. Les identifiants `F-xx` renvoient au
[cahier des charges](CAHIER_DES_CHARGES.md).

- [x] **Phase 0 — Préparation** : dossier, cahier des charges, architecture, squelette, premier commit.
- [x] **Phase 1 — Cœur** : `core.durations`, `core.clock`, `core.timer` (machine à états complète,
      événements, pause, modification, délai de grâce, report). F-01 à F-05, F-20, F-21, F-27.
- [x] **Phase 2 — Système et actions** : `system` (backends Windows/Linux, runners), `actions` (alimentation,
      script, notification, registre). F-10 à F-15, F-18, F-22, F-23.
- [x] **Phase 3 — Persistance et contrôleur** : `storage`, `app.controller`, journal, reprise après
      redémarrage. F-26, F-40 à F-42, F-09.
- [x] **Phase 4 — Interface graphique** : fenêtre principale, dialogue de grâce, confirmation à la fermeture,
      textes centralisés. F-06, F-24, F-30, F-32.
- [x] **Phase 5 — Ligne de commande** : `minuteur start …`, décompte terminal, codes de sortie. F-31.
- [x] **Phase 6 — Finitions** : préréglages, relance du dernier minuteur, instance unique, sons, thème.
      F-07, F-08, F-25, F-33.
- [ ] **Phase 7 — Distribution** : exécutables PyInstaller (Windows et Linux), guide utilisateur dans le
      README, recette manuelle complète, tag `v1.0.0`. NF-09.
  - [x] Script de construction, exécutables Windows construits et essayés en simulation, guide README.
  - [x] Exécutable Linux sans interface construit et essayé en simulation.
  - [ ] Exécutable Linux avec interface (nécessite `sudo apt install python3-tk`) et tests `gui` sous Linux.
  - [ ] Recette manuelle de [TESTS.md](TESTS.md) déroulée par l'utilisateur sur chaque OS.
  - [ ] Numéro de version 1.0.0 et tag `v1.0.0`, après la recette.

## Après la v1 (non planifié)

- F-16 scripts `.ps1` · F-17 enchaînement d'actions · F-34 zone de notification · F-35 pilotage d'une
  instance depuis un autre terminal · traduction anglaise · minuteurs multiples · récurrence.
