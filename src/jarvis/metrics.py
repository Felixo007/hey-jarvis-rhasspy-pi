from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter


@dataclass(slots=True)
class TurnTimings:
    wake_detected_at: float | None = None
    beep_started_at: float | None = None
    speech_ended_at: float | None = None
    transcript_ready_at: float | None = None
    first_sentence_ready_at: float | None = None
    first_audio_started_at: float | None = None
    completed_at: float | None = None

    def mark_wake(self) -> None:
        self.wake_detected_at = perf_counter()

    def mark_beep(self) -> None:
        self.beep_started_at = perf_counter()

    def mark_speech_end(self) -> None:
        self.speech_ended_at = perf_counter()

    def mark_transcript_ready(self) -> None:
        self.transcript_ready_at = perf_counter()

    def mark_first_sentence(self) -> None:
        if self.first_sentence_ready_at is None:
            self.first_sentence_ready_at = perf_counter()

    def mark_first_audio(self) -> None:
        if self.first_audio_started_at is None:
            self.first_audio_started_at = perf_counter()

    def mark_completed(self) -> None:
        self.completed_at = perf_counter()

    def _diff_ms(self, start: float | None, end: float | None) -> float | None:
        if start is None or end is None:
            return None
        return round((end - start) * 1000, 1)

    def as_report(self) -> dict[str, float | None]:
        return {
            "wake_to_beep_ms": self._diff_ms(self.wake_detected_at, self.beep_started_at),
            "speech_end_to_transcript_ms": self._diff_ms(self.speech_ended_at, self.transcript_ready_at),
            "transcript_to_first_sentence_ms": self._diff_ms(self.transcript_ready_at, self.first_sentence_ready_at),
            "first_sentence_to_audio_ms": self._diff_ms(self.first_sentence_ready_at, self.first_audio_started_at),
            "wake_to_first_audio_ms": self._diff_ms(self.wake_detected_at, self.first_audio_started_at),
            "wake_to_complete_ms": self._diff_ms(self.wake_detected_at, self.completed_at),
        }
