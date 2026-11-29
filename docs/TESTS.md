# Tests — Minuteur

Tous les tests sont exécutés **localement** sur la machine de développement (Windows 11 + WSL Ubuntu).
Il n'y a pas d'intégration continue.

## 1. Règle de sécurité

> **Aucun test automatique, aucune vérification faite par l'agent ne doit exécuter une vraie action
> d'alimentation** (extinction, redémarrage, veille, veille prolongée, verrouillage, fermeture de session).

- Les tests utilisent un `FakeRunner` qui enregistre les commandes sans les lancer.
- Les essais de bout en bout de l'application se font avec `--dry-run`.
- Les essais réels d'alimentation sont réservés à l'utilisateur (section 4).
- Les scripts exécutés pendant les tests sont créés dans un dossier temporaire et sont inoffensifs.

## 2. Environnements

### Windows (PowerShell, à la racine du dépôt)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
```

### Linux (WSL Ubuntu)

L'environnement virtuel est créé **dans le système de fichiers Linux** (pas dans `/mnt/c`) pour éviter tout
conflit avec le `.venv` Windows.

```powershell
wsl -d Ubuntu -- bash -lc "python3 -m venv ~/.venvs/minuteur && ~/.venvs/minuteur/bin/pip install -e '/mnt/c/Users/kriby/Documents/GitHub/Minuteur[dev]'"
wsl -d Ubuntu -- bash -lc "cd /mnt/c/Users/kriby/Documents/GitHub/Minuteur && ~/.venvs/minuteur/bin/python -m pytest"
```

État constaté le 2026-11-29 : WSL Ubuntu fournit Python 3.12.3 et l'environnement `~/.venvs/minuteur` est
créé. `python3-tk` est installé et WSLg fournit l'affichage : toute la suite y passe, tests `gui` compris.
Sur une autre machine, installer d'abord Tkinter (`sudo apt install python3-tk`), sans quoi les tests `gui`
sont ignorés.

Si `python3 -m venv` échoue (paquet `python3-venv` absent) ou si Python < 3.11, le signaler à l'utilisateur :
l'installation de paquets système demande son mot de passe `sudo`.

Un garde-fou de `tests/conftest.py` fait échouer tout test qui tenterait de créer un processus
d'alimentation ou de session (`shutdown`, `systemctl`, `rundll32`, `loginctl`…).

Les tests de `test_real_scripts.py` lancent réellement des scripts inoffensifs créés dans un dossier
temporaire, ainsi que les scripts d'`examples/`.

Les tests `gui` ouvrent de vraies fenêtres, masquées pour la plupart : quelques-unes peuvent clignoter.

La version minimale annoncée (Python 3.11.9) a été vérifiée sous Windows le 2026-11-29.

## 3. Stratégie

| Niveau | Cible | Moyen |
|---|---|---|
| Unitaire | `core` | Horloge factice avancée à la main ; chaque transition, chaque transition invalide. |
| Unitaire | `system` | Les deux backends sont testés sur les deux OS (ils ne font que produire des listes d'arguments). |
| Unitaire | `actions`, `storage` | `FakeRunner`, `tmp_path`, variable `MINUTEUR_HOME`. |
| Intégration | `app.controller` | Scénarios complets : démarrer → modifier → échéance → grâce → exécution simulée. |
| Intégration | script réel | Script temporaire `.bat` (Windows) / `.sh` (Linux) lancé par `SubprocessRunner` ; tests marqués `windows` / `linux`. |
| Interface | présentateur GUI, CLI | Sans écran. Les tests ouvrant une fenêtre sont marqués `gui` et ignorés sans affichage. |

Objectif : couverture ≥ 85 % sur `core`, `actions`, `system`, `storage`.

## 4. Recette manuelle (réservée à l'utilisateur)

Marche à suivre complète : [A_FAIRE.md](A_FAIRE.md).

À dérouler sur chaque OS avant une version. Enregistrer tout travail en cours au préalable. Lancer
l'application **sans** `--dry-run` à partir de l'essai 5 ; les essais 1 à 4 se font en simulation.
Utiliser de préférence l'exécutable construit par `tools/build.py`.

Points à surveiller sous Windows : la veille (essai 7) passe par .NET et non par `rundll32` ; vérifier que
la machine se met bien en veille, et en veille prolongée seulement avec l'action du même nom. La veille
prolongée est désactivée sur la machine de développement (`powercfg /hibernate on` pour l'essayer).

| # | Essai | Attendu | Windows | Linux |
|---|---|---|---|---|
| 1 | Minuteur `00:00:10`, simulation, extinction | Décompte, grâce, « simulation » dans le journal | ☐ | ☐ |
| 2 | Annuler pendant le décompte | Aucune action | ☐ | ☐ |
| 3 | Annuler pendant le délai de grâce | Aucune action | ☐ | ☐ |
| 4 | Pause, reprise, +5 min, changement d'action | Affichage et échéance cohérents | ☐ | ☐ |
| 5 | Script d'exemple (`examples/`) | Script exécuté, code de retour dans l'historique | ☐ | ☐ |
| 6 | Verrouiller la session | Session verrouillée | ☐ | ☐ |
| 7 | Mettre en veille | Veille effective | ☐ | ☐ |
| 8 | Redémarrer | Redémarrage | ☐ | ☐ |
| 9 | Éteindre | Extinction | ☐ | ☐ |
| 10 | Minuteur actif, fermer la fenêtre, choisir « Le laisser tourner » | Fenêtre réduite, décompte continu | ☐ | ☐ |
| 11 | Minuteur actif, tuer le processus (gestionnaire des tâches), relancer avant l'échéance | Le minuteur reprend | ☐ | ☐ |
| 12 | Idem, relancer après l'échéance | Question posée, rien d'exécuté sans réponse | ☐ | ☐ |
| 13 | Délai de grâce avec l'application réduite et une autre fenêtre au premier plan | Le dialogue apparaît devant | ☐ | ☐ |
| 14 | Mettre l'ordinateur en veille pendant un décompte, le réveiller après l'échéance | Délai de grâce complet avant l'action | ☐ | ☐ |
| 15 | Notification seule, et avertissements à 5 min / 1 min | Notification système et son | ☐ | ☐ |
| 16 | Lancer l'application une seconde fois, fenêtre réduite | La première fenêtre revient, pas de seconde | ☐ | ☐ |
| 17 | Enregistrer un préréglage, redémarrer l'application, le choisir | Formulaire rempli, rien ne démarre | ☐ | ☐ |
| 18 | Thème sombre dans les réglages | Toutes les fenêtres lisibles | ☐ | ☐ |
| 19 | Veille prolongée (si activée) | Hibernation effective | ☐ | ☐ |
| 20 | Fermer la session | Session fermée | ☐ | ☐ |
| 21 | Dialogue de saisie d'un préréglage ouvert au moment de l'échéance | « Annuler » du délai de grâce reste cliquable | ☐ | ☐ |
| 22 | Ligne de commande : `Ctrl+C` pendant le décompte puis pendant la grâce (`--dry-run`) | Annulé, code 130 | ☐ | ☐ |
| 23 | Liste « Action » ou « Préréglage » déroulée au moment de l'échéance (`--dry-run`) | Un seul dialogue de grâce, utilisable | ☐ | ☐ |
| 24 | Application ouverte, puis la relancer avec `--dry-run` | Avertissement : la simulation n'est pas transmise | ☐ | ☐ |
