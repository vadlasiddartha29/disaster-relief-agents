"""Small in-process event bus used by all agents and the live UI."""
from datetime import datetime, timezone
from typing import Any


class EventBus:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def publish(self, agent: str, message: str, reasoning: str, kind: str = "decision") -> dict[str, Any]:
        event = {"id": len(self.events) + 1, "timestamp": datetime.now(timezone.utc).isoformat(), "agent": agent, "message": message, "reasoning": reasoning, "kind": kind}
        self.events.append(event)
        return event

    def clear(self) -> None:
        self.events.clear()
