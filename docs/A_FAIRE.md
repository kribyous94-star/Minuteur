# À faire par vous — Minuteur

État au 2026-11-29. Tout ce qui pouvait être fait sans vous l'a été. Cochez au fur et à mesure.

**Avant tout essai réel : enregistrez votre travail et fermez vos documents.** Les essais 7, 8, 9, 19 et 20
de la recette interrompent la session.

## 1. Préparer (2 minutes)

- [ ] Ouvrir PowerShell à la racine du dépôt.
- [ ] Construire les exécutables à jour (`dist\` n'est pas versionné) :

```powershell
.venv\Scripts\python tools\build.py
```

- [ ] Premier lancement, **en simulation** :

```powershell
.\dist\windows\minuteur.exe --dry-run
```

Le tout premier lancement d'un exécutable fraîchement construit peut prendre plusieurs dizaines de secondes
(probablement l'analyse antivirus) ; les suivants prennent environ 2 s. Si l'antivirus le bloque,
autorisez-le ou utilisez `.venv\Scripts\python -m minuteur`.

## 2. Recette Windows (20 à 30 minutes)

Le détail de chaque essai et ses cases sont dans [TESTS.md](TESTS.md), section 4.

**En simulation** (`--dry-run`), sans aucun risque :

- [ ] Essais 1 à 4 : décompte, annulation pendant le décompte puis la grâce, pause, ajout de temps.
- [ ] Essais 10 à 13 : fermeture de la fenêtre, reprise après arrêt brutal, grâce au premier plan.
- [ ] Essais 16 à 18 : instance unique, préréglages, thème sombre.
- [ ] Essais 21 à 24 : boîte ouverte à l'échéance, `Ctrl+C`, liste déroulée à l'échéance.

**En réel** (sans `--dry-run`) :

- [ ] Essai 5 : script d'exemple `examples\exemple.bat`.
- [ ] Essai 15 : notification et son.
- [ ] Essai 6 : verrouiller.
- [ ] Essai 7 : veille. **À surveiller** : le PC doit se mettre en veille, pas en veille prolongée.
- [ ] Essai 14 : mise en veille pendant un décompte, réveil après l'échéance.
- [ ] Essai 20 : fermer la session.
- [ ] Essai 8 : redémarrer.
- [ ] Essai 9 : éteindre.
- [ ] Essai 19 : veille prolongée. Elle est désactivée sur ce PC ; pour l'essayer, dans un PowerShell
      **administrateur** (à refaire avec `off` ensuite si vous n'en voulez pas) :

```powershell
powercfg /hibernate on
```

## 3. Recette Linux

WSL a servi aux tests automatiques mais ne permet pas de juger la veille, l'extinction, les notifications ni
le son. Il faut un vrai bureau Linux (systemd), avec le dépôt cloné :

```bash
sudo apt install python3-tk python3-venv libnotify-bin
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev,build]"
.venv/bin/python -m pytest
.venv/bin/python -m minuteur --dry-run
```

- [ ] Dérouler la même recette, colonne Linux (avec `examples/exemple.sh`).
- [ ] Vérifier en particulier si l'extinction et la veille marchent sans mot de passe sur votre
      distribution (aucune élévation de privilèges n'est demandée par l'application).

Si vous n'avez pas de machine Linux, dites-le : la v1.0.0 peut sortir en annonçant Linux comme non validé.

## 4. Décisions à confirmer

Répondez « d'accord » ou indiquez ce que vous voulez changer.

- [ ] Une saisie `90` signifie 90 **minutes**.
- [ ] Après une veille qui dépasse l'échéance, au moins 30 s de grâce s'affichent avant une extinction ou un
      script, **même si vous avez désactivé** le délai de grâce.
- [ ] La simple notification n'a pas de délai de grâce.
- [ ] Sous Windows, un script dont le chemin ou les arguments contiennent `& | < > ^ % ! "` est refusé.
- [ ] La veille Windows passe par .NET et non par la commande `rundll32` prévue au départ.
- [ ] Un script est arrêté au bout de 60 minutes par défaut (réglable, `0` = jamais). Préférez-vous aucun
      délai par défaut ?

## 5. Ce qui a été installé sur votre machine

- Dans `.venv` et dans `~/.venvs/minuteur` (WSL) : pytest, pytest-cov, ruff, PyInstaller.
- Dans WSL Ubuntu : le paquet `python3-tk` et ses dépendances (installés avec `wsl -u root`).
- Pour un essai avec Python 3.11 : des environnements jetables dans le dossier temporaire de la session.

## 6. Publier la v1.0.0 (après la recette)

Le plus simple : dites à l'agent « la recette est bonne ». Il passera la version à 1.0.0, cochera la phase 7,
mettra le journal à jour, posera le tag `v1.0.0` et le poussera.

À la main : changer `__version__` dans `src/minuteur/__init__.py` en `1.0.0`, renommer « Non publié » en
`1.0.0` dans `CHANGELOG.md`, cocher la phase 7 dans `docs/ROADMAP.md`, commiter, puis :

```powershell
git tag -a v1.0.0 -m "Minuteur 1.0.0"
```

```powershell
git push origin main v1.0.0
```

## 7. Si un essai échoue

Notez le numéro de l'essai et joignez la fin du journal :

```powershell
Get-Content "$env:APPDATA\Minuteur\minuteur.log" -Tail 40 -Encoding UTF8
```
