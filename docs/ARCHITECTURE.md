# Architecture — Minuteur

## 1. Choix techniques

| Sujet | Choix | Raison |
|---|---|---|
| Langage | Python ≥ 3.11 | Présent sur la machine de développement et sur toute distribution Linux ; même code sur les deux OS. |
| Interface graphique | Tkinter | Bibliothèque standard : aucune dépendance, fonctionne sous Windows et Linux. |
| Ligne de commande | `argparse` | Bibliothèque standard. |
| Persistance | Fichiers JSON | Lisibles, suffisants pour des réglages, un état et un historique. |
| Tests / qualité | pytest, pytest-cov, ruff | Dépendances de développement uniquement. |
| Distribution | PyInstaller | Un exécutable par OS, sans Python installé chez l'utilisateur. |

## 2. Principe directeur

La logique est séparée en couches. **Seule la couche `system` connaît l'OS, seul `runner` lance des
processus, seule `ui` connaît Tkinter.** Tout le reste est du Python pur, testable sans horloge réelle, sans
écran et sans risque d'éteindre la machine.

```mermaid
flowchart TD
    GUI[ui.gui — Tkinter] --> CTRL
    CLI[ui.cli — argparse] --> CTRL
    CTRL[app.controller — TimerController] --> TIMER[core.timer — machine à états]
    CTRL --> ACT[actions — Shutdown, RunScript, Notify…]
    CTRL --> STORE[storage — réglages, état, historique]
    TIMER --> CLOCK[core.clock — horloge injectable]
    ACT --> SYS[system — backend Windows / Linux]
    ACT --> RUN[system.runner — exécution des commandes]
```

Règle de dépendance : les flèches ne vont que vers le bas. `core` n'importe rien d'autre du projet.

## 3. Arborescence

```
Minuteur/
├── CLAUDE.md                  règles permanentes pour l'agent de développement
├── README.md
├── CHANGELOG.md
├── pyproject.toml
├── docs/
│   ├── CAHIER_DES_CHARGES.md
│   ├── ARCHITECTURE.md
│   ├── ROADMAP.md             phases et avancement (cases à cocher)
│   ├── TESTS.md               stratégie de test + recette manuelle
│   └── PROMPT_DEVELOPPEMENT.md
├── examples/                  scripts inoffensifs pour les essais
├── tools/                     construction des exécutables (build.py)
├── src/minuteur/
│   ├── __main__.py            point d'entrée : GUI par défaut, CLI si sous-commande
│   ├── core/
│   │   ├── durations.py       analyse de « 1h30 », « 01:30:00 », « 23:30 » ; heure cible ; formatage
│   │   ├── clock.py           Clock (protocole), SystemClock
│   │   └── timer.py           Timer, TimerState, événements
│   ├── actions/
│   │   ├── base.py            Action (protocole), ActionResult, registre
│   │   ├── power.py           Shutdown, Reboot, Sleep, Hibernate, Lock, Logout
│   │   ├── script.py          RunScript
│   │   └── notify.py          Notify
│   ├── system/
│   │   ├── base.py            SystemBackend (protocole), get_backend()
│   │   ├── windows.py         WindowsBackend
│   │   ├── linux.py           LinuxBackend
│   │   ├── runner.py          CommandRunner, SubprocessRunner, DryRunRunner
│   │   └── instance_lock.py   verrou d'instance unique
│   ├── storage/
│   │   ├── paths.py           dossiers de données selon l'OS
│   │   ├── settings.py        réglages + préréglages
│   │   ├── state.py           état du minuteur actif (reprise)
│   │   └── history.py         historique
│   ├── app/
│   │   ├── controller.py      TimerController : orchestre tout, sans interface
│   │   ├── formatting.py      mise en forme commune aux deux interfaces
│   │   ├── instance.py        instance unique : verrou et demande d'affichage
│   │   ├── logging_setup.py   journal avec rotation
│   │   └── i18n.py            textes de l'interface (français)
│   └── ui/
│       ├── gui/               presenter.py (sans Tkinter), main_window.py, dialogs.py, theme.py
│       └── cli.py             sous-commandes start, resume, last, preset, presets, history, actions
└── tests/                     miroir de src/minuteur
```

## 4. Le minuteur (`core.timer`)

Machine à états pure : pas de fil d'exécution, pas d'entrée/sortie, pas de `time.sleep`. L'appelant fournit
une horloge et appelle `tick()` régulièrement (Tkinter : `root.after(200, …)` ; CLI : boucle).

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RUNNING: start(durée | heure cible)
    RUNNING --> PAUSED: pause()
    PAUSED --> RUNNING: resume()
    RUNNING --> GRACE: échéance atteinte
    GRACE --> RUNNING: postpone(+n min)
    GRACE --> FIRED: fin du délai de grâce / fire_now()
    RUNNING --> CANCELLED: cancel()
    PAUSED --> CANCELLED: cancel()
    GRACE --> CANCELLED: cancel()
    FIRED --> [*]
    CANCELLED --> [*]
```

Décisions :

- **L'échéance est une heure absolue** (UTC, « aware »). Le temps restant est recalculé à chaque `tick()` :
  `restant = échéance − maintenant`. Pas de décrémentation d'un compteur, donc pas de dérive, et une mise en
  veille de la machine est naturellement prise en compte (F-27).
- **Pause** : on mémorise le temps restant ; à la reprise, `échéance = maintenant + restant`.
- **Modification** (`add(delta)`, `set_remaining(d)`) : possible en `RUNNING` et `PAUSED` ; le temps restant
  ne peut pas devenir négatif (plancher à 0 → passage en `GRACE` au prochain `tick`).
- **Délai de grâce** de durée 0 : `RUNNING → FIRED` directement.
- **Réveil après une veille** : une échéance détectée avec plus de 5 s de retard applique le
  `late_grace_period` (le contrôleur y met au moins 30 s pour une action destructive, même si le délai de
  grâce est désactivé). Un trou de plus de 5 s entre deux `tick()` **pendant** le délai de grâce fait
  recommencer celui-ci en entier : on ne déclenche jamais une action sans que l'utilisateur ait pu la voir.
- Un `Timer` est à usage unique ; `start(durée)` et `start_at(heure absolue)` sont les deux entrées.
- **Avertissements** : seuls les seuils inférieurs au temps restant sont armés ; si plusieurs sont franchis
  d'un coup, seul le plus proche de l'échéance est signalé.
- `tick()` renvoie la liste des **événements** survenus (`WarningReached(5 min)`, `GraceStarted`, `Fired`…)
  que le contrôleur traduit en notifications et en exécution d'action. Le `Timer` n'exécute jamais rien
  lui-même.
- Toute transition invalide lève `InvalidTransition`.

## 5. Les actions (`actions`)

```python
class Action(Protocol):
    id: str                 # « shutdown », « run_script »…
    destructive: bool       # True → délai de grâce imposé
    def validate(self, backend: SystemBackend) -> list[Problem]: ...  # [] si OK
    def execute(self, backend: SystemBackend, runner: CommandRunner) -> ActionResult: ...
    def to_dict(self) -> dict: ...                                  # persistance
```

- Une erreur de validation est un `Problem(code, detail)` : le texte français est choisi dans
  `app/i18n.py`, ce qui évite à `actions` de dépendre d'une couche supérieure.
- `destructive` vaut `True` pour l'alimentation et les scripts, `False` pour la notification, qui n'est donc
  pas précédée du délai de grâce.
- Un **registre** associe `id` → classe, pour reconstruire une action depuis le JSON (état, préréglages).
- Les actions d'alimentation demandent la commande au backend puis la confient au runner.
- `RunScript(path, args, cwd, timeout)` vérifie l'existence du fichier et l'extension autorisée par le
  backend, capture la sortie et le code de retour.

## 6. La couche système (`system`)

`SystemBackend` renvoie des **listes d'arguments** ; il ne lance rien. Il est donc testable sur n'importe
quel OS (on peut tester `LinuxBackend` sous Windows).

| Action | Windows | Linux |
|---|---|---|
| Éteindre | `shutdown /s /t 0` | `systemctl poweroff` |
| Redémarrer | `shutdown /r /t 0` | `systemctl reboot` |
| Veille | PowerShell : `Application.SetSuspendState('Suspend', …)` ¹ | `systemctl suspend` |
| Veille prolongée | `shutdown /h` | `systemctl hibernate` |
| Verrouiller | `rundll32 user32.dll,LockWorkStation` | `loginctl lock-session` |
| Fermer la session | `shutdown /l` | `loginctl terminate-session $XDG_SESSION_ID` |
| Script | `cmd.exe /d /c call <fichier.bat>` ² | fichier exécutable : direct ; sinon `sh <fichier.sh>` |

¹ La commande classique `rundll32 powrprof.dll,SetSuspendState` a été écartée : elle met en veille
**prolongée** quand celle-ci est activée. La méthode .NET demande explicitement la veille. Effet réel à
confirmer par la recette manuelle.

² `call` évite que `cmd.exe` ne retire les guillemets d'un chemin contenant des espaces. Comme `cmd.exe`
interprète certains caractères même dans une liste d'arguments, un chemin ou un argument contenant
`& | < > ^ % ! "` (ou `, ; =` sans espace) est refusé à la validation (NF-05).

Les exécutables Windows sont désignés par leur chemin complet dans `System32`, pour qu'un fichier
`shutdown.exe` placé dans le dossier courant ne soit jamais lancé à leur place.

Disponibilité (F-18) : sous Windows, la veille prolongée dépend du registre (`HibernateEnabled`) ; sous
Linux, de la présence de `systemctl` / `loginctl`, de `/sys/power/state` et de `XDG_SESSION_ID`.

Autres responsabilités du backend : extensions de script autorisées, disponibilité d'une action
(`is_available(action_id)`), dossier de données, commandes de notification et de son. La mise au premier
plan est faite par Tkinter (`-topmost`), identique sur les deux OS.

`CommandRunner` est le **seul** endroit qui appelle `subprocess` :

- `SubprocessRunner` : exécution réelle (`shell=False`, délai maximal qui termine tout l'arbre de
  processus, capture de la fin de la sortie via des fichiers temporaires) ;
- `DryRunRunner` : journalise la commande et renvoie un succès ;
- `FakeRunner` (dans `tests/`) : enregistre les appels pour les assertions.

## 7. Persistance (`storage`)

| Fichier | Contenu |
|---|---|
| `settings.json` | délai de grâce, avertissements, son, thème, préréglages, dernier minuteur |
| `instance.lock`, `instance.json` | instance unique |
| `state.json` | minuteur actif : état, échéance UTC, restant si en pause, action sérialisée |
| `history.jsonl` | une ligne par minuteur terminé : `executed`, `simulated`, `failed`, `cancelled`, `abandoned` |
| `minuteur.log` | journal avec rotation |

Emplacement : `%APPDATA%\Minuteur` (Windows), `$XDG_CONFIG_HOME/minuteur` ou `~/.config/minuteur` (Linux),
surchargeable par la variable `MINUTEUR_HOME` (utilisée par les tests).

Écriture atomique (fichier temporaire + `os.replace`). Chaque fichier porte un champ `version` ; un fichier
illisible est renommé en `.corrompu` et remplacé par les valeurs par défaut.

## 8. Contrôleur (`app.controller`)

`TimerController` est l'unique point d'entrée des interfaces :

```
start(spec, action, dry_run) · relaunch_last() · save_preset() · delete_preset() · pause() · resume() · cancel() · add(delta) · set_remaining(d)
change_action(action) · postpone(delta) · fire_now() · tick() -> list[événements] · snapshot()
restore() · resolve_pending(execute) · update_settings(settings)
```

À chaque changement il met à jour `state.json` ; à `Fired` il exécute l'action dans un **fil dédié** (un
script peut être long) puis écrit l'historique. Les interfaces ne font qu'afficher `snapshot()` et relayer
les clics.

`state.json` est effacé **avant** l'exécution, pour qu'une extinction ne laisse rien à reprendre. Le
résultat de l'action revient à l'interface sous la forme d'un événement `ActionFinished` renvoyé par
`tick()` : l'interface n'est jamais touchée depuis le fil d'exécution.

Au lancement, `restore()` relit `state.json` et applique F-26 : un minuteur en cours ou en pause reprend ;
si l'échéance est passée, il reste en attente jusqu'à `resolve_pending()`, et « exécuter » repasse par un
délai de grâce d'au moins 30 s. Un champ `dry_run` absent ou douteux est lu comme « simulation ».

`force_dry_run=True` (option `--dry-run` de l'application) impose la simulation à tous les minuteurs, y
compris repris. Les notifications d'avertissement et les sons restent réels.

### Instance unique (F-25)

L'interface graphique et les commandes `start`, `resume`, `last`, `preset` détiennent un verrou de fichier
(`instance.lock`, libéré par l'OS même après un plantage) dans le dossier de données. L'interface ouvre en
plus une prise réseau sur `127.0.0.1` dont le port et un jeton aléatoire sont écrits dans `instance.json` :
un second lancement s'y connecte pour demander à la première fenêtre de revenir, puis se termine. Cette
prise ne sait rien faire d'autre ; le fil d'écoute ne touche jamais à Tkinter.

### Garde-fous

- Pendant un minuteur, la case « Simulation » est toujours alignée sur lui ; un préréglage ne la change pas.
  La relance peut ajouter la simulation, jamais l'ôter.
- `--dry-run` sur une application déjà ouverte affiche qu'il n'a pas été transmis (code de sortie 1).
- « Annuler et quitter » ne ferme pas si l'action est partie entre-temps ou si l'annulation n'a pas pu être
  écrite. Un `state.json` impossible à supprimer est neutralisé (`"state": "finished"`).
- `state.json` conserve les options propres au minuteur (`--grace`, `--no-sound`).
- Le verrou d'instance reste détenu tant qu'une action s'exécute, même fenêtre fermée.

## 9. Interfaces (`ui`)

- **GUI** : la vue Tkinter ne contient aucune règle métier. Tout ce qui se calcule (texte du temps restant,
  boutons actifs selon l'état) vit dans un *présentateur* testable sans écran. Les tests qui ouvrent une
  vraie fenêtre sont marqués `@pytest.mark.gui` et ignorés sans affichage disponible. Les questions
  bloquantes passent par un objet `Prompts`, remplacé par une doublure dans les tests. Dans le dialogue de
  grâce, fermer, Échap et Entrée **annulent** : la fenêtre peut surgir pendant que l'utilisateur tape. Ce
  dialogue prend la main sur toute autre boîte modale. La case « Simulation » s'applique immédiatement au
  minuteur en cours et se fige pendant le délai de grâce.
- **CLI** : le minuteur tourne au premier plan dans le terminal ; `Ctrl+C` annule. Code de sortie : `0`
  action exécutée (ou simulée), `1` erreur ou échec de l'action, `2` usage, `130` annulé. Un minuteur
  interrompu (`state.json`) n'est jamais écrasé sans `--replace` ; `minuteur resume` le reprend et demande
  confirmation si son échéance est passée.

## 10. Distribution

`tools/build.py` appelle PyInstaller (mode un seul fichier). Windows reçoit deux exécutables, car un même
fichier ne peut pas être à la fois une application sans console et un outil de terminal : `minuteur.exe`
refuse les sous-commandes (un minuteur invisible serait impossible à annuler). Sous Linux, le `runner`
rétablit `LD_LIBRARY_PATH` pour que les scripts et `systemctl` n'héritent pas des bibliothèques embarquées.

## 11. Conventions

- Identifiants de code en **anglais**, docstrings, commentaires, documentation et textes d'interface en
  **français**.
- Annotations de type partout ; `dataclasses` gelées pour les valeurs.
- Aucune chaîne d'interface en dur hors de `app/i18n.py`.
- Heures : toujours `datetime` « aware » en UTC en interne ; conversion en heure locale à l'affichage.
