# Minuteur — règles permanentes pour l'agent

Minuteur multiplateforme (Windows / Linux) en Python + Tkinter qui exécute une action à l'échéance.
Lire avant de coder : [docs/CAHIER_DES_CHARGES.md](docs/CAHIER_DES_CHARGES.md),
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/ROADMAP.md](docs/ROADMAP.md), [docs/TESTS.md](docs/TESTS.md).

## Règle absolue

**Ne jamais exécuter une vraie action d'alimentation sur cette machine** : pas de `shutdown`,
`systemctl poweroff|reboot|suspend|hibernate`, `rundll32 … SetSuspendState|LockWorkStation`, `loginctl`,
ni directement, ni via les tests, ni via l'application. Tests : `FakeRunner`. Essais de l'application :
`--dry-run`. Les essais réels sont réservés à l'utilisateur (recette manuelle de `docs/TESTS.md`).

## Responsabilités de l'agent

- **Tests** : écrits avec le code, exécutés localement sur Windows (`.venv`) et sur Linux (WSL Ubuntu).
  Pas de GitHub Actions, pas de CLI GitHub (`gh`).
- **Documentation** : README, `docs/`, `CHANGELOG.md` et `docs/ROADMAP.md` mis à jour dans le même commit
  que le code qu'ils décrivent.
- **Commits et push** : voir ci-dessous.

## Commandes

```powershell
.venv\Scripts\python -m pytest --cov
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format .
wsl -d Ubuntu -- bash -lc "cd /mnt/c/Users/kriby/Documents/GitHub/Minuteur && ~/.venvs/minuteur/bin/python -m pytest"
```

Mise en place des environnements : `docs/TESTS.md`.

## Git

- Branche `main`, dépôt distant `origin`.
- Commits atomiques, messages en français au format Conventional Commits :
  `feat(core): …`, `fix(system): …`, `test: …`, `docs: …`, `chore: …`.
- Avant chaque commit : `pytest` vert sur les deux OS et `ruff check` sans erreur.
- `git push` après chaque phase terminée (ou lot cohérent de commits). Jamais de `--force`, jamais de
  `--no-verify`, jamais de réécriture d'historique déjà poussé.
- Si le push échoue (pas de dépôt distant, authentification, divergence) : s'arrêter et le signaler.

## Conventions de code

- Respecter le découpage en couches de l'architecture : seul `system/runner.py` appelle `subprocess`,
  seul `system/` teste l'OS, seul `ui/gui/` importe `tkinter`, `core/` n'importe rien du projet.
- Identifiants en anglais ; docstrings, commentaires, documentation, textes d'interface en français.
- Textes d'interface uniquement dans `app/i18n.py`.
- Annotations de type partout ; heures internes en UTC « aware ».
- Aucune dépendance d'exécution hors bibliothèque standard sans accord de l'utilisateur.
