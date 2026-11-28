# Prompt de développement

À coller tel quel dans une nouvelle session Claude Code ouverte à la racine du dépôt. Le même prompt sert
pour toutes les phases : l'avancement est lu dans `docs/ROADMAP.md`.

---

```text
Tu poursuis le développement de Minuteur, un minuteur pour Windows et Linux (Python + Tkinter) qui exécute
une action à l'échéance s'il n'est pas annulé : extinction, redémarrage, veille, script .bat sous Windows ou
.sh sous Linux, notification.

Avant d'écrire du code, lis en entier CLAUDE.md, docs/CAHIER_DES_CHARGES.md, docs/ARCHITECTURE.md,
docs/ROADMAP.md et docs/TESTS.md, puis regarde `git log --oneline -15` et `git status` pour savoir où en est
le projet. Ces documents font autorité : le cahier des charges dit quoi construire, l'architecture dit
comment le découper, la feuille de route dit dans quel ordre.

Ta mission dans cette session : réaliser la première phase non cochée de docs/ROADMAP.md, entièrement, puis
enchaîner sur la suivante tant que tout est vert. Ne t'arrête pas entre deux phases pour demander la
permission de continuer.

Tu es seul responsable de quatre choses, en plus du code.

1. Les tests. Ils s'écrivent avec le code, pas après. Tu les exécutes toi-même sur cette machine : sous
   Windows dans l'environnement .venv, et sous Linux dans WSL Ubuntu (commandes dans docs/TESTS.md ; crée les
   environnements s'ils n'existent pas). Il n'y a pas d'intégration continue et il n'y en aura pas : n'ajoute
   aucun workflow GitHub Actions et n'utilise pas la CLI GitHub (`gh`). Une phase n'est terminée que si
   pytest passe sur les deux systèmes et que `ruff check` et `ruff format --check` ne signalent rien. Si un
   test échoue, corrige la cause ; ne désactive pas le test et n'affaiblis pas l'assertion.

2. La sécurité de cette machine. C'est le poste de travail de l'utilisateur : une extinction ou une mise en
   veille réelle lui ferait perdre son travail et interromprait ta session. N'exécute donc jamais une vraie
   action d'alimentation, ni directement, ni par un test, ni en lançant l'application. Les tests passent par
   un FakeRunner ; quand tu essaies l'application de bout en bout, c'est toujours avec --dry-run. Les essais
   réels sont faits par l'utilisateur à partir de la recette manuelle de docs/TESTS.md, que tu tiens à jour.

3. La documentation. README.md, docs/ et CHANGELOG.md évoluent dans le même commit que le code qu'ils
   décrivent. Si tu t'écartes de l'architecture pour une bonne raison, modifie docs/ARCHITECTURE.md et
   explique la raison dans le message de commit. Quand une phase est finie, coche-la dans docs/ROADMAP.md.
   Le README doit toujours décrire ce qui fonctionne réellement, pas ce qui est prévu.

4. Les commits et les push. Commits atomiques en français au format Conventional Commits, chacun laissant
   le dépôt dans un état où les tests passent. À la fin de chaque phase, pousse sur origin/main avec un
   simple `git push`. Jamais de --force, jamais de --no-verify. Si le push échoue, n'essaie pas de
   contourner : arrête-toi et explique l'erreur.

Quelques points où il est facile de se tromper :

- Le minuteur est une machine à états pure pilotée par une horloge injectée ; l'échéance est une heure
  absolue en UTC et le temps restant se recalcule à chaque tick. Ne décrémente pas un compteur et n'utilise
  pas time.sleep dans core.
- Les backends système renvoient des listes d'arguments et ne lancent rien : teste LinuxBackend et
  WindowsBackend sur les deux systèmes. Seul system/runner.py appelle subprocess, toujours sans shell.
- La vue Tkinter ne contient pas de logique : ce qui se calcule vit dans un présentateur testé sans écran.
  WSL peut ne pas avoir d'affichage ; les tests marqués `gui` doivent alors être ignorés proprement, pas
  échouer.
- Les tests ne doivent jamais écrire dans le vrai dossier de données de l'utilisateur : passe par
  MINUTEUR_HOME et tmp_path.
- Ne rajoute pas de dépendance d'exécution : la v1 tient dans la bibliothèque standard.

Quand tu t'arrêtes (fin de session, blocage réel, ou décision qui appartient à l'utilisateur), termine par
un compte rendu court : phases terminées, résultat exact des tests sur chaque système, ce qui a été poussé,
ce que l'utilisateur doit vérifier à la main, et la prochaine étape. Si quelque chose n'a pas pu être testé,
dis-le explicitement.
```
