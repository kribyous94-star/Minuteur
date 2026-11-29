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
