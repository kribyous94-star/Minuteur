# Cahier des charges — Minuteur

Version 1.0 du document — 2026-11-28

## 1. Objet

**Minuteur** est une application de bureau pour **Windows** et **Linux** qui lance un compte à rebours et
exécute automatiquement une **action** à son échéance, sauf si l'utilisateur l'annule entre-temps.

Exemples d'usage :

- éteindre l'ordinateur dans 1 h 30 (fin d'un téléchargement, d'un film, d'un rendu) ;
- mettre en veille à 23 h 30 ;
- lancer un script de sauvegarde `.bat` (Windows) ou `.sh` (Linux) dans 20 minutes.

## 2. Périmètre

| Dans le périmètre (v1) | Hors périmètre (v1) |
|---|---|
| Un minuteur actif à la fois | Plusieurs minuteurs simultanés |
| Interface graphique + ligne de commande | Application mobile / web |
| Windows 10/11 et Linux (systemd) | macOS |
| Actions système et scripts locaux | Actions distantes (SSH, réseau) |
| Planification ponctuelle | Planification récurrente (cron) |

## 3. Exigences fonctionnelles

Priorités : **M** = indispensable (v1), **S** = souhaitable (v1 si possible), **C** = confort (après v1).

### 3.1 Minuteur

| Id | Exigence | Prio |
|---|---|---|
| F-01 | Démarrer un minuteur à partir d'une **durée** (`90`, `1h30`, `45m`, `01:30:00`). | M |
| F-02 | Démarrer un minuteur à partir d'une **heure cible** (`23:30` → aujourd'hui, ou demain si l'heure est passée). | M |
| F-03 | **Annuler** le minuteur à tout moment : aucune action n'est exécutée. | M |
| F-04 | **Mettre en pause** et **reprendre** le minuteur. | M |
| F-05 | **Modifier** un minuteur en cours ou en pause : ajouter/retirer du temps (+1, +5, +15 min…), fixer une nouvelle durée restante, changer l'action ou ses paramètres. | M |
| F-06 | Afficher le temps restant (hh:mm:ss), l'heure d'échéance prévue et l'action programmée. | M |
| F-07 | **Relancer** rapidement le dernier minuteur utilisé. | S |
| F-08 | **Préréglages** enregistrables (ex. « Extinction 1 h », « Sauvegarde 20 min »). | S |
| F-09 | **Historique** des minuteurs (début, échéance, action, résultat). | S |

### 3.2 Actions de fin de minuteur

| Id | Exigence | Prio |
|---|---|---|
| F-10 | **Éteindre** l'ordinateur. | M |
| F-11 | **Redémarrer** l'ordinateur. | M |
| F-12 | **Mettre en veille** ; **veille prolongée** si le système la propose. | M |
| F-13 | **Verrouiller** la session ; **fermer** la session. | S |
| F-14 | **Exécuter un script** : `.bat` / `.cmd` sous Windows, `.sh` sous Linux, avec arguments optionnels et répertoire de travail. | M |
| F-15 | **Notification seule** (message + son), sans autre action. | M |
| F-16 | Exécuter un script `.ps1` sous Windows. | C |
| F-17 | Enchaîner **plusieurs actions** (ex. script puis extinction, l'extinction n'ayant lieu que si le script réussit). | C |
| F-18 | Une action indisponible sur le système (ex. veille prolongée désactivée) est signalée et non sélectionnable. | S |

### 3.3 Sécurité d'usage

| Id | Exigence | Prio |
|---|---|---|
| F-20 | **Délai de grâce** : à l'échéance, un décompte final (30 s par défaut, réglable, désactivable) s'affiche au premier plan avec les boutons *Annuler*, *Reporter (+5 / +10 min)* et *Exécuter maintenant*. | M |
| F-21 | **Avertissement préalable** : notification à T-5 min et T-1 min (réglable). | S |
| F-22 | **Mode simulation** (`--dry-run` / case à cocher) : l'action est journalisée mais jamais exécutée. | M |
| F-23 | Validation du script **au démarrage** du minuteur (fichier présent, extension autorisée pour l'OS) puis de nouveau à l'échéance. | M |
| F-24 | Fermer la fenêtre avec un minuteur actif demande confirmation (annuler le minuteur / laisser tourner en arrière-plan). | M |
| F-25 | **Instance unique** : relancer l'application ramène la fenêtre existante au lieu de créer un second minuteur. | S |
| F-26 | **Reprise** : un minuteur actif survit à un plantage ou à la fermeture de l'application. Au redémarrage, si l'échéance n'est pas passée il reprend ; si elle est passée, l'application **demande** quoi faire et n'exécute jamais l'action silencieusement. | S |
| F-27 | **Mise en veille pendant le décompte** : l'échéance est une heure absolue. Si l'ordinateur se réveille après l'échéance, le délai de grâce complet s'affiche avant toute action. | M |

### 3.4 Interface

| Id | Exigence | Prio |
|---|---|---|
| F-30 | **Interface graphique** simple : saisie durée/heure, choix de l'action, gros affichage du temps restant, boutons Démarrer / Pause / Annuler / +temps. | M |
| F-31 | **Ligne de commande** : `minuteur start 1h30 --action shutdown`, décompte dans le terminal, `Ctrl+C` pour annuler. | S |
| F-32 | Interface en **français** ; textes centralisés pour permettre une traduction ultérieure. | M |
| F-33 | Thème clair / sombre. | C |
| F-34 | Icône dans la zone de notification avec temps restant et menu rapide. | C |
| F-35 | Piloter une instance en cours depuis un autre terminal (`minuteur status`, `cancel`, `add 10m`). | C |

### 3.5 Configuration et journalisation

| Id | Exigence | Prio |
|---|---|---|
| F-40 | Réglages persistants : délai de grâce, avertissements, son, dernière action, préréglages. | M |
| F-41 | Fichiers de données dans l'emplacement standard de l'OS : `%APPDATA%\Minuteur` (Windows), `$XDG_CONFIG_HOME/minuteur` ou `~/.config/minuteur` (Linux). | M |
| F-42 | **Journal** horodaté avec rotation : démarrage, modification, annulation, exécution, code de retour et sortie des scripts. | M |

## 4. Exigences non fonctionnelles

| Id | Exigence |
|---|---|
| NF-01 | **Portabilité** : même code source pour Windows 10/11 et Linux ; les différences sont isolées dans une couche dédiée. |
| NF-02 | **Dépendances** : aucune dépendance d'exécution hors bibliothèque standard Python en v1. |
| NF-03 | **Précision** : l'action se déclenche à ± 1 s de l'échéance (hors délai de grâce) ; aucune dérive cumulative. |
| NF-04 | **Sobriété** : < 1 % CPU en décompte, < 60 Mo de mémoire. |
| NF-05 | **Sécurité** : aucune élévation de privilèges ; les commandes sont lancées sous forme de liste d'arguments, jamais par concaténation dans un shell ; seules les extensions de script prévues pour l'OS sont acceptées. |
| NF-06 | **Robustesse** : écritures de fichiers atomiques ; un fichier de configuration corrompu est ignoré (valeurs par défaut) et signalé, sans plantage. |
| NF-07 | **Testabilité** : la logique du minuteur ne dépend ni de l'horloge réelle, ni de l'interface, ni du système ; aucun test n'exécute de vraie action d'alimentation. |
| NF-08 | **Qualité** : couverture de tests ≥ 85 % sur `core`, `actions`, `system`, `storage` ; `ruff` sans erreur. |
| NF-09 | **Distribution** : exécutable autonome Windows (`.exe`) et Linux produit avec PyInstaller, sans installation de Python requise. |

## 5. Contraintes techniques

- Langage : **Python ≥ 3.11**.
- Interface graphique : **Tkinter** (bibliothèque standard).
- Tests : **pytest** ; qualité : **ruff**.
- Tests exécutés **localement** : Windows natif + Linux via WSL (Ubuntu). Pas de GitHub Actions.
- Gestion de version : git, dépôt GitHub, branche `main`.

## 6. Critères d'acceptation de la v1

1. Sous Windows et sous Linux, un minuteur de 10 s en mode simulation affiche le décompte, puis le délai de
   grâce, puis journalise l'action sans l'exécuter.
2. Annuler pendant le décompte **ou** pendant le délai de grâce empêche toute exécution.
3. Pause, reprise, +5 min et changement d'action fonctionnent pendant le décompte.
4. Un script `.bat` (Windows) et un script `.sh` (Linux) d'exemple sont exécutés à l'échéance ; leur code de
   retour apparaît dans le journal et l'historique.
5. Extinction, redémarrage et veille validés manuellement par l'utilisateur sur chaque OS
   (voir [TESTS.md](TESTS.md)).
6. Toutes les exigences **M** sont couvertes, la suite de tests passe sur les deux OS.

## 7. Risques identifiés

| Risque | Parade |
|---|---|
| Extinction involontaire avec perte de travail | Délai de grâce au premier plan, avertissements, mode simulation, confirmation à la fermeture. |
| Extinction de la machine de développement pendant les tests | Exécuteur de commandes factice dans les tests ; règle absolue dans [CLAUDE.md](../CLAUDE.md). |
| Commandes différentes selon les distributions Linux | `systemctl`/`loginctl` en priorité, détection de disponibilité, repli documenté. |
| Veille de l'ordinateur pendant le décompte | Échéance en heure absolue (F-27). |
| Script bloquant ou interminable | Exécution dans un fil dédié, délai maximal réglable, résultat journalisé. |
