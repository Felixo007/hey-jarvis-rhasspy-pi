from __future__ import annotations

from abc import ABC, abstractmethod

from jarvis.audio import AudioBuffer, AudioOutput
from jarvis.config import TtsConfig
from jarvis.wyoming import WyomingClient, WyomingEvent


class Synthesizer(ABC):
    @abstractmethod
    async def speak_text(self, text: str) -> None:
        raise NotImplementedError


class MockSynthesizer(Synthesizer):
    def __init__(self) -> None:
        self.spoken_texts: list[str] = []

    async def speak_text(self, text: str) -> None:
        self.spoken_texts.append(text)


class WyomingPiperSynthesizer(Synthesizer):
    def __init__(self, config: TtsConfig, audio_output: AudioOutput) -> None:
        self._config = config
        self._audio_output = audio_output
        self._client = WyomingClient(config.uri)

    async def speak_text(self, text: str) -> None:
        connection = await self._client.connect()
        pcm_parts: list[bytes] = []
        rate = self._config.output_rate
        width = 2
        channels = 1
        try:
            await connection.send(
                WyomingEvent(
                    "synthesize",
                    {
                        "text": text,
                        "voice": {
                            "name": self._config.voice_name,
                        },
                    },
                )
            )
            while True:
                event = await connection.receive()
                if event.type == "audio-start":
                    if event.data:
                        rate = int(event.data.get("rate", rate))
                        width = int(event.data.get("width", width))
                        channels = int(event.data.get("channels", channels))
                elif event.type == "audio-chunk":
                    pcm_parts.append(event.payload)
                elif event.type == "audio-stop":
                    break
            await self._audio_output.play(AudioBuffer(b"".join(pcm_parts), rate=rate, width=width, channels=channels))
        finally:
            await connection.close()
