# Minuteur

Minuteur pour **Windows** et **Linux** qui exécute une action à la fin du compte à rebours s'il n'a pas été
annulé : éteindre, redémarrer ou mettre en veille l'ordinateur, lancer un script `.bat` (Windows) ou `.sh`
(Linux), ou simplement notifier.

> **État : en cours de développement.** L'avancement est suivi dans [docs/ROADMAP.md](docs/ROADMAP.md).
> La logique du minuteur, les actions et la persistance existent, mais aucune interface ne permet encore
> de lancer un minuteur.

## Fonctionnalités prévues (v1)

- Démarrage par durée (`1h30`, `45m`) ou par heure cible (`23:30`).
- Annulation, pause, reprise, ajout/retrait de temps, changement d'action en cours de route.
- Délai de grâce avant l'action, avec annulation ou report.
- Mode simulation : l'action est journalisée sans être exécutée.
- Interface graphique et ligne de commande.
- Préréglages, historique, reprise après fermeture de l'application.

## Documentation

| Document | Contenu |
|---|---|
| [Cahier des charges](docs/CAHIER_DES_CHARGES.md) | Besoin, exigences, critères d'acceptation |
| [Architecture](docs/ARCHITECTURE.md) | Choix techniques, couches, machine à états |
| [Feuille de route](docs/ROADMAP.md) | Phases et avancement |
| [Tests](docs/TESTS.md) | Stratégie, commandes, recette manuelle |
| [Prompt de développement](docs/PROMPT_DEVELOPPEMENT.md) | Consigne à donner à l'agent pour poursuivre |

## Développement

Prérequis : Python ≥ 3.11.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m minuteur --version
```

Sous Linux, remplacer `.venv\Scripts\python` par `.venv/bin/python`.
