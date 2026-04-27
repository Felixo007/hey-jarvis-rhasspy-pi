from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio

from jarvis.audio import AudioBuffer
from jarvis.config import AsrConfig
from jarvis.wyoming import WyomingClient, WyomingEvent


class Transcriber(ABC):
    @abstractmethod
    async def transcribe(self, audio: AudioBuffer) -> str:
        raise NotImplementedError


class MockTranscriber(Transcriber):
    def __init__(self, transcript: str) -> None:
        self._transcript = transcript

    async def transcribe(self, audio: AudioBuffer) -> str:
        return self._transcript


class WyomingTranscriber(Transcriber):
    def __init__(self, config: AsrConfig) -> None:
        self._config = config
        self._client = WyomingClient(config.uri)

    async def transcribe(self, audio: AudioBuffer) -> str:
        if audio.is_empty:
            return ""

        connection = await self._client.connect()
        try:
            await connection.send(
                WyomingEvent(
                    "transcribe",
                    {
                        "name": self._config.model_name,
                        "language": self._config.language,
                    },
                )
            )
            await connection.send(
                WyomingEvent(
                    "audio-start",
                    {
                        "rate": audio.rate,
                        "width": audio.width,
                        "channels": audio.channels,
                    },
                )
            )
            chunk_bytes = 4096
            for idx in range(0, len(audio.pcm), chunk_bytes):
                chunk = audio.pcm[idx : idx + chunk_bytes]
                await connection.send(
                    WyomingEvent(
                        "audio-chunk",
                        {
                            "rate": audio.rate,
                            "width": audio.width,
                            "channels": audio.channels,
                        },
                        payload=chunk,
                    )
                )
            await connection.send(WyomingEvent("audio-stop"))

            transcript_parts: list[str] = []
            while True:
                event = await connection.receive()
                if event.type == "transcript":
                    text = str((event.data or {}).get("text", "")).strip()
                    return text or "".join(transcript_parts).strip()
                if event.type == "transcript-chunk":
                    transcript_parts.append(str((event.data or {}).get("text", "")))
                if event.type == "transcript-stop":
                    return "".join(transcript_parts).strip()
        finally:
            await connection.close()
