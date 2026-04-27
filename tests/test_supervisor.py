import asyncio
import unittest
from pathlib import Path

from jarvis.audio import AudioBuffer, AudioOutput, Recorder
from jarvis.config import load_config
from jarvis.llm import MockChatModel
from jarvis.stt import MockTranscriber
from jarvis.supervisor import JarvisSupervisor
from jarvis.tts import MockSynthesizer
from jarvis.wakeword import ManualWakeWordEngine


class RecordingAudioOutput(AudioOutput):
    def __init__(self) -> None:
        self.beep_count = 0
        self.played: list[AudioBuffer] = []

    async def play(self, audio: AudioBuffer) -> None:
        self.played.append(audio)

    async def play_beep(self) -> None:
        self.beep_count += 1


class DummyRecorder(Recorder):
    async def record_until_silence(self) -> AudioBuffer:
        return AudioBuffer(b"\x00\x00" * 160, rate=16000)

    async def calibrate(self, seconds: float) -> float:
        return 123.0


class SupervisorTests(unittest.IsolatedAsyncioTestCase):
    async def test_benchmark_runs_full_pipeline(self) -> None:
        config = load_config(Path("config/jarvis.toml.example"))
        audio_output = RecordingAudioOutput()
        synthesizer = MockSynthesizer()
        supervisor = JarvisSupervisor(
            config=config,
            wakeword=ManualWakeWordEngine("hey_jarvis"),
            recorder=DummyRecorder(),
            transcriber=MockTranscriber("Wie spaet ist es?"),
            chat_model=MockChatModel("Es ist Testzeit. Ich laufe lokal."),
            synthesizer=synthesizer,
            audio_output=audio_output,
        )

        result = await supervisor.run_benchmark("Wie spaet ist es?")
        self.assertEqual(result.transcript, "Wie spaet ist es?")
        self.assertIn("Es ist Testzeit.", result.response_text)
        self.assertEqual(audio_output.beep_count, 1)
        self.assertGreaterEqual(len(synthesizer.spoken_texts), 1)
        self.assertIsNotNone(result.timings.as_report()["wake_to_complete_ms"])

    async def test_empty_transcript_returns_idle(self) -> None:
        config = load_config(Path("config/jarvis.toml.example"))
        audio_output = RecordingAudioOutput()
        supervisor = JarvisSupervisor(
            config=config,
            wakeword=ManualWakeWordEngine("hey_jarvis"),
            recorder=DummyRecorder(),
            transcriber=MockTranscriber(""),
            chat_model=MockChatModel(""),
            synthesizer=MockSynthesizer(),
            audio_output=audio_output,
        )

        result = await supervisor.run_benchmark("")
        self.assertEqual(result.transcript, "")
        self.assertEqual(result.response_text, "")
        self.assertEqual(audio_output.beep_count, 1)
