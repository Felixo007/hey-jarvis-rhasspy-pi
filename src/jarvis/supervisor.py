from __future__ import annotations

from dataclasses import dataclass
import logging

from jarvis.audio import AlsaAudioOutput, AlsaRecorder, AudioOutput, Recorder
from jarvis.config import JarvisConfig
from jarvis.llm import ChatModel, LiteRtLmChatModel
from jarvis.metrics import TurnTimings
from jarvis.state import AssistantState, AssistantStateMachine
from jarvis.stt import Transcriber, WyomingTranscriber
from jarvis.text import sentence_stream
from jarvis.tts import Synthesizer, WyomingPiperSynthesizer
from jarvis.wakeword import ManualWakeWordEngine, OpenWakeWordWyomingEngine, WakeWordEngine


@dataclass(slots=True)
class TurnResult:
    transcript: str
    response_text: str
    timings: TurnTimings


class JarvisSupervisor:
    def __init__(
        self,
        config: JarvisConfig,
        wakeword: WakeWordEngine,
        recorder: Recorder,
        transcriber: Transcriber,
        chat_model: ChatModel,
        synthesizer: Synthesizer,
        audio_output: AudioOutput,
    ) -> None:
        self._config = config
        self._wakeword = wakeword
        self._recorder = recorder
        self._transcriber = transcriber
        self._chat_model = chat_model
        self._synthesizer = synthesizer
        self._audio_output = audio_output
        self._state = AssistantStateMachine()
        self._logger = logging.getLogger("jarvis.supervisor")

    @classmethod
    def from_config(cls, config: JarvisConfig) -> JarvisSupervisor:
        audio_output = AlsaAudioOutput(config.audio)
        recorder = AlsaRecorder(config.audio, config.asr, config.runtime)
        transcriber = WyomingTranscriber(config.asr)
        chat_model = LiteRtLmChatModel(config.llm)
        synthesizer = WyomingPiperSynthesizer(config.tts, audio_output)
        wakeword: WakeWordEngine
        if config.wakeword.engine == "manual":
            wakeword = ManualWakeWordEngine(config.wakeword.keyword_name)
        else:
            wakeword = OpenWakeWordWyomingEngine(config.audio, config.wakeword)
        return cls(config, wakeword, recorder, transcriber, chat_model, synthesizer, audio_output)

    async def run_forever(self) -> None:
        self._config.ensure_directories()
        while True:
            await self._wakeword.wait_for_wake()
            await self._handle_turn()

    async def run_benchmark(self, transcript_override: str) -> TurnResult:
        return await self._handle_turn(transcript_override=transcript_override)

    async def calibrate_audio(self, seconds: float) -> float:
        return await self._recorder.calibrate(seconds)

    async def _handle_turn(self, transcript_override: str | None = None) -> TurnResult:
        timings = TurnTimings()
        timings.mark_wake()
        self._state.transition(AssistantState.WAKE_DETECTED)

        await self._audio_output.play_beep()
        timings.mark_beep()

        transcript = transcript_override or ""
        if transcript_override is None:
            self._state.transition(AssistantState.LISTENING)
            audio = await self._recorder.record_until_silence()
            timings.mark_speech_end()

            if audio.is_empty:
                self._logger.warning("No speech detected after wake word.")
                self._state.reset()
                timings.mark_completed()
                return TurnResult(transcript="", response_text="", timings=timings)

            self._state.transition(AssistantState.TRANSCRIBING)
            transcript = await self._transcriber.transcribe(audio)
            timings.mark_transcript_ready()
        else:
            self._state.transition(AssistantState.LISTENING)
            self._state.transition(AssistantState.TRANSCRIBING)
            timings.mark_speech_end()
            timings.mark_transcript_ready()

        if not transcript.strip():
            self._logger.warning("Empty transcript, returning to idle.")
            self._state.reset()
            timings.mark_completed()
            return TurnResult(transcript="", response_text="", timings=timings)

        self._state.transition(AssistantState.GENERATING)
        response_parts: list[str] = []
        first_audio_marked = False
        async for sentence in sentence_stream(self._chat_model.generate(transcript)):
            if not sentence:
                continue
            response_parts.append(sentence)
            timings.mark_first_sentence()
            self._state.transition(AssistantState.SPEAKING)
            if not first_audio_marked:
                timings.mark_first_audio()
                first_audio_marked = True
            await self._synthesizer.speak_text(sentence)
            self._state.transition(AssistantState.GENERATING)

        response_text = " ".join(part.strip() for part in response_parts if part.strip()).strip()
        self._state.reset()
        timings.mark_completed()
        return TurnResult(transcript=transcript, response_text=response_text, timings=timings)
