# Minuteur

Minuteur pour **Windows** et **Linux** qui exécute une action à la fin du compte à rebours s'il n'a pas été
annulé : éteindre, redémarrer ou mettre en veille l'ordinateur, lancer un script `.bat` (Windows) ou `.sh`
(Linux), ou simplement notifier.

> **État : en cours de développement.** L'avancement est suivi dans [docs/ROADMAP.md](docs/ROADMAP.md).
> L'interface graphique et la ligne de commande fonctionnent, mais la version 1.0 n'est pas publiée : les
> actions d'alimentation réelles n'ont pas encore été validées à la main (voir la
> [recette](docs/TESTS.md)). Sous Linux, seuls des essais dans WSL ont été faits, pas sur un vrai bureau.

## Installation

### Exécutables autonomes

Aucun exécutable n'est publié : on les construit soi-même, sur l'OS visé (voir
[Construire les exécutables](#construire-les-exécutables)). Ils s'utilisent sans Python installé :

| Système | Fichier | Usage |
|---|---|---|
| Windows | `minuteur.exe` | interface graphique (double-clic) ; `--dry-run` possible |
| Windows | `minuteur-cli.exe` | ligne de commande |
| Linux | `minuteur` | les deux : sans argument l'interface, avec une sous-commande le terminal |

`minuteur.exe` n'a pas de console : il refuse les sous-commandes, pour ne jamais lancer un minuteur
invisible. Dans les exemples ci-dessous, remplacez `python -m minuteur` par l'exécutable.

### Depuis les sources

Prérequis : Python ≥ 3.11 avec Tkinter (sous Ubuntu / Debian : `sudo apt install python3-tk`).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m minuteur --dry-run
```

Sous Linux, remplacer `.venv\Scripts\python` par `.venv/bin/python`.

L'option `--dry-run` impose la **simulation** : les actions sont journalisées mais jamais exécutées.
Retirez-la pour un usage réel.

## Utilisation

1. Saisir une **durée** (`90` = 90 minutes, `1h30`, `45m`, `90s`, `01:30:00`) ou une **heure** (`23:30`,
   aujourd'hui ou demain si elle est passée).
2. Choisir l'action : éteindre, redémarrer, mettre en veille, veille prolongée, verrouiller, fermer la
   session, exécuter un script ou notifier. Les actions que le système ne propose pas sont signalées et
   absentes de la liste.
3. **Démarrer**.

Pendant le décompte : **Pause / Reprendre**, **Annuler**, boutons **−5 à +15 min**, **Fixer le temps
restant** (avec la durée saisie) et **Changer l'action**.

### Préréglages et relance

**Relancer le dernier** redémarre le minuteur précédent. **Enregistrer…** conserve la saisie, l'action et le
mode simulation sous un nom ; choisir un préréglage remplit le formulaire sans démarrer.

Les **Réglages** portent sur le délai de grâce, les avertissements, le son et le thème clair ou sombre.

Une seule instance tourne à la fois : relancer l'application ramène la fenêtre existante.

### Avant l'action

- Des notifications préviennent 5 min et 1 min avant l'échéance (réglable).
- À l'échéance, un **délai de grâce** de 30 s (réglable, désactivable) s'affiche au premier plan : *Annuler*,
  *Reporter +5 / +10 min* ou *Exécuter maintenant*. Fermer cette fenêtre, Échap ou Entrée annulent.
- Si l'ordinateur sort de veille après l'échéance, le délai de grâce s'affiche toujours (au moins 30 s, même
  s'il est désactivé) avant une action d'alimentation ou un script.
- La simple notification n'a pas de délai de grâce.

### Scripts

Sous Windows `.bat` ou `.cmd`, sous Linux `.sh`. Les arguments se séparent par des espaces ; utiliser des
guillemets autour d'un argument qui en contient. Le script est lancé dans son propre dossier, sans fenêtre de
console et sans clavier (un `pause` ne bloque pas). Il est arrêté au bout d'un **délai maximal** de 60 minutes,
réglable (« Délai max » ou `--timeout MINUTES`, `0` = aucun). Son code de retour et
la fin de sa sortie sont consignés. Sous Windows, les caractères `& | < > ^ % ! "` sont refusés dans le
chemin et les arguments, car `cmd.exe` les interpréterait. Des scripts inoffensifs pour essayer se trouvent
dans [examples/](examples/).

### Fermeture et reprise

Fermer la fenêtre pendant qu'une action s'exécute demande confirmation. Fermer la fenêtre avec un minuteur actif propose d'annuler le minuteur, de le laisser tourner (fenêtre
réduite) ou de revenir. Si l'application s'arrête autrement (plantage, redémarrage), le minuteur reprend au
lancement suivant ; si son échéance est passée, l'application **demande** quoi faire.

### Ligne de commande

Le minuteur tourne au premier plan dans le terminal ; `Ctrl+C` annule.

```powershell
.venv\Scripts\python -m minuteur start 1h30 --action shutdown --dry-run
.venv\Scripts\python -m minuteur start 23:30 --action sleep
.venv\Scripts\python -m minuteur start 20m --script examples\exemple.bat --arg bonjour
.venv\Scripts\python -m minuteur start 5m --action notify --message "Le thé est prêt"
.venv\Scripts\python -m minuteur actions
.venv\Scripts\python -m minuteur history
.venv\Scripts\python -m minuteur last
.venv\Scripts\python -m minuteur presets
.venv\Scripts\python -m minuteur preset "Nuit"
```

Options de `start` : `--grace SECONDES` (0 = aucun), `--timeout MINUTES` (scripts), `--no-sound`, `--dry-run`, `--replace`. Si un minuteur a
été interrompu, `minuteur resume` le reprend (et demande confirmation si son échéance est passée) ;
`start --replace` l'abandonne.

Codes de sortie : `0` action exécutée ou simulée, `1` erreur, `2` usage, `130` annulé.

### Fichiers

Réglages, état, historique et journal (`minuteur.log`) sont dans `%APPDATA%\Minuteur` (Windows) ou
`~/.config/minuteur` (Linux). La variable `MINUTEUR_HOME` désigne un autre dossier.

## Documentation

| Document | Contenu |
|---|---|
| [À faire](docs/A_FAIRE.md) | Ce qui reste à faire à la main avant la v1.0.0 |
| [Cahier des charges](docs/CAHIER_DES_CHARGES.md) | Besoin, exigences, critères d'acceptation |
| [Architecture](docs/ARCHITECTURE.md) | Choix techniques, couches, machine à états |
| [Feuille de route](docs/ROADMAP.md) | Phases et avancement |
| [Tests](docs/TESTS.md) | Stratégie, commandes, recette manuelle |
| [Prompt de développement](docs/PROMPT_DEVELOPPEMENT.md) | Consigne à donner à l'agent pour poursuivre |

## Développement

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest --cov
```

### Construire les exécutables

Sous Windows :

```powershell
.venv\Scripts\python -m pip install -e ".[build]"
.venv\Scripts\python tools\build.py
```

Le résultat est dans `dist\windows\`. Sous Linux, avec Tkinter installé
(`sudo apt install python3-tk`), lancer `python tools/build.py` ; le résultat est dans `dist/linux/`.
`--cli-only` construit une version sans interface graphique. PyInstaller ne compile pas d'un OS vers
l'autre. Un exécutable Linux ne fonctionne que sur une distribution au moins aussi récente que celle qui
l'a construit.
