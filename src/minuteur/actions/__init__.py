"""Actions exécutables à l'échéance : alimentation, script, notification.

Importer ce paquet remplit le registre.
"""

from minuteur.actions.base import (
    Action,
    ActionError,
    ActionResult,
    Problem,
    action_class,
    action_from_dict,
    action_ids,
)
from minuteur.actions.notify import Notify
from minuteur.actions.power import Hibernate, Lock, Logout, PowerAction, Reboot, Shutdown, Sleep
from minuteur.actions.script import RunScript

__all__ = [
    "Action",
    "ActionError",
    "ActionResult",
    "Hibernate",
    "Lock",
    "Logout",
    "Notify",
    "PowerAction",
    "Problem",
    "Reboot",
    "RunScript",
    "Shutdown",
    "Sleep",
    "action_class",
    "action_from_dict",
    "action_ids",
]
