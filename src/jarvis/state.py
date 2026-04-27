from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class AssistantState(StrEnum):
    IDLE = "idle"
    WAKE_DETECTED = "wake_detected"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    GENERATING = "generating"
    SPEAKING = "speaking"


VALID_TRANSITIONS: dict[AssistantState, set[AssistantState]] = {
    AssistantState.IDLE: {AssistantState.WAKE_DETECTED},
    AssistantState.WAKE_DETECTED: {AssistantState.LISTENING, AssistantState.IDLE},
    AssistantState.LISTENING: {AssistantState.TRANSCRIBING, AssistantState.IDLE},
    AssistantState.TRANSCRIBING: {AssistantState.GENERATING, AssistantState.IDLE},
    AssistantState.GENERATING: {AssistantState.SPEAKING, AssistantState.IDLE},
    AssistantState.SPEAKING: {AssistantState.GENERATING, AssistantState.IDLE},
}


@dataclass(slots=True)
class AssistantStateMachine:
    state: AssistantState = AssistantState.IDLE
    history: list[AssistantState] = field(default_factory=lambda: [AssistantState.IDLE])

    def transition(self, new_state: AssistantState) -> None:
        allowed = VALID_TRANSITIONS[self.state]
        if new_state not in allowed:
            raise ValueError(f"Invalid transition: {self.state} -> {new_state}")
        self.state = new_state
        self.history.append(new_state)

    def reset(self) -> None:
        self.state = AssistantState.IDLE
        self.history.append(AssistantState.IDLE)

    @property
    def is_busy(self) -> bool:
        return self.state != AssistantState.IDLE
