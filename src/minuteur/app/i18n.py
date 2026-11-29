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
    "problem.timeout_invalid": "Le délai maximal doit être positif.",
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
    # Ligne de commande
    "cli.description": "Minuteur qui exécute une action à l'échéance s'il n'est pas annulé.",
    "cli.help.dry_run": "simulation : les actions sont journalisées mais jamais exécutées",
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
