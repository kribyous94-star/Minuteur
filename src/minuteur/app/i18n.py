"""Tous les textes affichés à l'utilisateur (français)."""

from __future__ import annotations

from datetime import timedelta

from minuteur.actions import Action, Problem, RunScript
from minuteur.core.durations import DurationError

TEXTS: dict[str, str] = {
    "app.name": "Minuteur",
    # Actions
    "action.shutdown": "Éteindre",
    "action.reboot": "Redémarrer",
    "action.sleep": "Mettre en veille",
    "action.hibernate": "Veille prolongée",
    "action.lock": "Verrouiller la session",
    "action.logout": "Fermer la session",
    "action.run_script": "Exécuter un script",
    "action.notify": "Notification",
    # Erreurs de validation d'une action
    "problem.unavailable": "Action indisponible sur ce système : {detail}.",
    "problem.script_missing": "Aucun script n'a été choisi.",
    "problem.script_not_found": "Script introuvable : {detail}",
    "problem.script_extension": "Extension non autorisée sur ce système (attendu : {detail}).",
    "problem.cwd_not_found": "Dossier de travail introuvable : {detail}",
    "problem.script_unsafe": "Caractère interdit dans le chemin ou un argument : {detail}",
    "problem.timeout_invalid": "Délai maximal invalide : nombre de minutes, 0 = aucun.",
    "problem.notification_unavailable": "Notification système indisponible.",
    "problem.unexpected": "Erreur inattendue : {detail}",
    # Erreurs de saisie
    "duration.empty": "Saisissez une durée (1h30, 45m) ou une heure (23:30).",
    "duration.format": "Saisie non reconnue : « {text} ». Exemples : 90, 1h30, 45m, 23:30.",
    "duration.zero": "La durée doit être supérieure à zéro.",
    "duration.too_long": "Durée trop longue (999 heures au plus).",
    "duration.time": "Heure invalide : « {text} ».",
    # Notifications
    "notify.default": "Le minuteur est terminé.",
    "warning.message": "« {action} » dans {delay}.",
    "grace.message": "« {action} » va être exécuté. Annulez si nécessaire.",
    "unit.hours": "{value} h",
    "unit.minutes": "{value} min",
    "unit.seconds": "{value} s",
    # Résultats
    "outcome.executed": "Exécuté",
    "outcome.simulated": "Simulé",
    "outcome.failed": "Échec",
    "outcome.cancelled": "Annulé",
    "outcome.abandoned": "Abandonné",
    "warning.corrupted": "Fichier illisible mis de côté (.corrompu) : {files}.",
    # Ligne de commande
    "cli.description": "Minuteur qui exécute une action à l'échéance s'il n'est pas annulé.",
    "cli.help.dry_run": "simulation : les actions sont journalisées mais jamais exécutées",
    "cli.metavar.command": "commande",
    "cli.help.last": "relancer le dernier minuteur",
    "cli.help.preset": "lancer un préréglage",
    "cli.help.presets": "lister les préréglages",
    "cli.help.name": "nom du préréglage",
    "cli.error.unknown_preset": "Préréglage inconnu : {name}",
    "cli.no_presets": "Aucun préréglage (ils s'enregistrent depuis l'interface graphique).",
    "cli.already_running": "Minuteur est déjà ouvert : une seule instance à la fois.",
    "cli.help.start": "lancer un minuteur dans ce terminal (Ctrl+C l'annule)",
    "cli.help.resume": "reprendre le minuteur interrompu",
    "cli.help.history": "afficher l'historique",
    "cli.help.actions": "lister les actions et leur disponibilité",
    "cli.help.spec": "durée (90, 1h30, 45m, 01:30:00) ou heure (23:30)",
    "cli.help.action": "action exécutée à l'échéance (inutile avec --script)",
    "cli.help.script": "script à exécuter",
    "cli.help.arg": "argument du script, répétable (--arg=-x pour un argument commençant par -)",
    "cli.help.message": "message de la notification",
    "cli.help.grace": "délai de grâce en secondes pour ce minuteur (0 = aucun)",
    "cli.help.no_sound": "aucun son",
    "cli.help.timeout": "délai maximal du script en minutes (60 par défaut, 0 = aucun)",
    "cli.help.replace": "abandonner le minuteur interrompu et démarrer celui-ci",
    "cli.error.grace": "le délai de grâce va de 0 à {maximum} secondes",
    "cli.error.no_action": "Précisez --action (ou --script). Voir « minuteur actions ».",
    "cli.error.script_options": "--script, --arg et --timeout ne vont qu'avec l'action run_script.",
    "cli.error.message_option": "--message ne va qu'avec l'action notify.",
    "cli.started": "{action} — échéance : {time}. Ctrl+C pour annuler.",
    "cli.countdown": "{time}  {action}",
    "cli.countdown_grace": "Exécution dans {time}  {action}  (Ctrl+C pour annuler)",
    "cli.warning": "Plus que {delay}.",
    "cli.grace_started": "Échéance atteinte : délai de grâce, Ctrl+C pour annuler.",
    "cli.cancelled": "Minuteur annulé : aucune action exécutée.",
    "cli.too_late": "L'action a déjà commencé : elle ne peut plus être annulée.",
    "cli.saved_timer": (
        "Un minuteur interrompu existe. « minuteur resume » pour le reprendre,"
        " ou --replace pour l'abandonner."
    ),
    "cli.nothing_to_resume": "Aucun minuteur à reprendre.",
    "cli.confirm": "[o/N] ",
    "cli.kept": "Sans réponse : le minuteur est conservé, rien n'est exécuté.",
    "cli.history_empty": "Historique vide.",
    "cli.history_details": "(début {start}, échéance {deadline})",
    "cli.unavailable": "indisponible",
    # Interface graphique
    "ui.state.idle": "Prêt",
    "ui.state.running": "En cours",
    "ui.state.paused": "En pause",
    "ui.state.grace": "Exécution imminente",
    "ui.state.fired": "Terminé",
    "ui.state.cancelled": "Annulé",
    "ui.executing": "Action en cours…",
    "ui.deadline": "Échéance : {time}",
    "ui.deadline_paused": "Échéance si reprise maintenant : {time}",
    "ui.tomorrow": "demain {time}",
    "ui.action": "Action : {action}",
    "ui.simulation_banner": "SIMULATION — aucune action réelle",
    "ui.spec": "Durée ou heure",
    "ui.spec_hint": "Exemples : 90 (minutes), 1h30, 45m, 01:30:00, 23:30",
    "ui.action_label": "Action",
    "ui.unavailable": "Indisponible sur ce système : {actions}",
    "ui.script": "Script",
    "ui.browse": "Parcourir…",
    "ui.arguments": "Arguments",
    "ui.message": "Message",
    "ui.dry_run": "Simulation (aucune action exécutée)",
    "ui.start": "Démarrer",
    "ui.pause": "Pause",
    "ui.resume": "Reprendre",
    "ui.cancel": "Annuler",
    "ui.adjust": "{value:+d} min",
    "ui.set_remaining": "Fixer le temps restant",
    "ui.change_action": "Changer l'action",
    "ui.history": "Historique",
    "ui.settings": "Réglages",
    "ui.choose_script": "Choisir un script",
    "ui.script_files": "Scripts",
    "ui.all_files": "Tous les fichiers",
    "ui.relaunch": "Relancer le dernier",
    "ui.preset": "Préréglage",
    "ui.preset.save": "Enregistrer…",
    "ui.preset.delete": "Supprimer",
    "ui.preset.name": "Nom du préréglage :",
    "ui.settings.theme": "Thème",
    "ui.theme.light": "Clair",
    "ui.theme.dark": "Sombre",
    "ui.error.no_last": "Aucun minuteur à relancer.",
    "ui.error.preset_unavailable": "Ce préréglage utilise une action indisponible ici.",
    "ui.already_running": "Un minuteur tourne déjà (dans un terminal ou une autre fenêtre).",
    "ui.timeout": "Délai max (min)",
    "ui.error.state_not_saved": (
        "Minuteur annulé, mais son fichier d'état n'a pas pu être effacé : il pourrait être proposé"
        " au prochain lancement."
    ),
    "ui.too_late": "Trop tard : l'action a déjà été lancée, elle n'a pas été annulée.",
    "ui.preset.real": "Attention : ce préréglage n'est pas en simulation.",
    "ui.quit_running": (
        "Une action est en cours d'exécution. Quitter quand même ?\n\n"
        "Elle continuera sans fenêtre ; son résultat sera dans l'historique."
    ),
    "ui.dry_run_not_applied": (
        "Minuteur est déjà ouvert : l'option --dry-run n'a PAS été transmise à cette instance."
        " Vérifiez la case « Simulation » avant de démarrer."
    ),
    "ui.history.start": "Début",
    "ui.history.deadline": "Échéance",
    # Délai de grâce
    "ui.grace.title": "Minuteur — exécution imminente",
    "ui.grace.message": "« {action} » sera exécuté dans",
    "ui.grace.postpone": "Reporter +{value} min",
    "ui.grace.now": "Exécuter maintenant",
    # Fermeture et reprise
    "ui.close.title": "Minuteur en cours",
    "ui.close.message": "Un minuteur est actif. Que faire ?",
    "ui.close.cancel_timer": "Annuler le minuteur et quitter",
    "ui.close.keep": "Le laisser tourner (réduire la fenêtre)",
    "ui.close.back": "Revenir",
    "ui.pending.title": "Minuteur arrivé à échéance",
    "ui.pending.question": (
        "L'échéance de « {action} » ({time}) est passée pendant que l'application était fermée."
        "\n\nExécuter l'action maintenant ? (un délai de grâce s'affichera)"
    ),
    "ui.pending.simulated": (
        "L'échéance de « {action} » ({time}, simulation) est passée pendant que l'application était"
        " fermée.\n\nSimuler l'action maintenant ?"
    ),
    # Résultats
    "ui.result.done": "« {action} » : exécuté.",
    "ui.result.simulated": "« {action} » : simulé, rien n'a été exécuté.",
    "ui.result.failed": "« {action} » a échoué. {reason}",
    "ui.result.timeout": "Délai maximal dépassé.",
    "ui.result.code": "Code de retour : {code}.",
    # Historique et réglages
    "ui.history.title": "Historique",
    "ui.history.date": "Fin",
    "ui.history.action": "Action",
    "ui.history.outcome": "Résultat",
    "ui.history.code": "Code",
    "ui.settings.title": "Réglages",
    "ui.settings.grace": "Délai de grâce (secondes, 0 = aucun)",
    "ui.settings.warnings": "Avertissements (minutes avant, ex. 5, 1)",
    "ui.settings.sound": "Son",
    "ui.settings.save": "Enregistrer",
    "ui.close_window": "Fermer",
    "ui.ok": "OK",
    # Erreurs
    "ui.error.title": "Minuteur",
    "ui.error.arguments": "Arguments : un guillemet n'est pas fermé.",
    "ui.error.busy": "Un minuteur est déjà actif.",
    "ui.error.transition": "Commande impossible dans l'état actuel.",
    "ui.error.settings": "Réglages invalides : grâce de 0 à 600 s, avertissements en minutes.",
    "ui.error.no_display": "Interface graphique indisponible : {detail}",
}


def tr(key: str, **params: object) -> str:
    """Texte associé à ``key``, avec ses paramètres."""
    return TEXTS[key].format(**params)


def action_label(action_id: str) -> str:
    return TEXTS.get(f"action.{action_id}", action_id)


def describe_action(action: Action) -> str:
    label = action_label(action.id)
    if isinstance(action, RunScript):
        name = action.path.replace("\\", "/").rsplit("/", 1)[-1]
        return f"{label} : {name}"
    return label


def describe_problem(problem: Problem) -> str:
    detail = problem.detail
    if problem.code == "unavailable":
        detail = action_label(detail)
    return tr(f"problem.{problem.code}", detail=detail)


def describe_duration_error(error: DurationError) -> str:
    return tr(f"duration.{error.code}", text=error.text)


def describe_delay(delay: timedelta) -> str:
    """Délai court en toutes unités : « 5 min », « 1 h », « 30 s »."""
    seconds = round(delay.total_seconds())
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [
        tr(f"unit.{unit}", value=value)
        for unit, value in (("hours", hours), ("minutes", minutes), ("seconds", seconds))
        if value
    ]
    return " ".join(parts) or tr("unit.seconds", value=0)
