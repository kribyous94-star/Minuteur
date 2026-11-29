"""Notification seule : message et son, sans autre effet."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from minuteur.actions.base import ActionError, ActionResult, Problem, register
from minuteur.system.base import SystemBackend
from minuteur.system.runner import CommandRunner

_TIMEOUT = 30.0


@register
@dataclass(frozen=True)
class Notify:
    id: ClassVar[str] = "notify"
    destructive: ClassVar[bool] = False

    message: str = ""
    title: str = "Minuteur"
    sound: bool = True

    def validate(self, backend: SystemBackend) -> list[Problem]:
        return []

    def execute(self, backend: SystemBackend, runner: CommandRunner) -> ActionResult:
        if self.sound:
            sound = backend.sound_command()
            if sound is not None:
                runner.run(sound, timeout=_TIMEOUT)  # un son absent n'est pas un échec
        command = backend.notification_command(self.title, self.message)
        if command is None:
            # L'interface affiche de toute façon le message ; on le signale seulement au journal.
            return ActionResult(success=True, problems=(Problem("notification_unavailable"),))
        return ActionResult.from_command(runner.run(command, timeout=_TIMEOUT))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "message": self.message, "title": self.title, "sound": self.sound}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Notify:
        message = data.get("message", "")
        title = data.get("title", "Minuteur")
        sound = data.get("sound", True)
        if not (isinstance(message, str) and isinstance(title, str) and isinstance(sound, bool)):
            raise ActionError(f"notification mal décrite : {data!r}")
        return cls(message=message, title=title, sound=sound)
