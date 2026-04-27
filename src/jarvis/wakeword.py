from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import asyncio

from jarvis.audio import AlsaChunkSource, AudioConfig
from jarvis.config import WakeWordConfig
from jarvis.wyoming import WyomingClient, WyomingEvent


@dataclass(slots=True)
class WakeDetection:
    name: str
    timestamp_ms: int | None = None


class WakeWordEngine(ABC):
    @abstractmethod
    async def wait_for_wake(self) -> WakeDetection:
        raise NotImplementedError


class ManualWakeWordEngine(WakeWordEngine):
    def __init__(self, keyword_name: str) -> None:
        self._keyword_name = keyword_name

    async def wait_for_wake(self) -> WakeDetection:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, input, "Press Enter to simulate wake word... ")
        return WakeDetection(name=self._keyword_name)


class OpenWakeWordWyomingEngine(WakeWordEngine):
    def __init__(self, audio: AudioConfig, wakeword: WakeWordConfig) -> None:
        self._audio = audio
        self._wakeword = wakeword
        self._client = WyomingClient(wakeword.uri)

    async def wait_for_wake(self) -> WakeDetection:
        connection = await self._client.connect()
        try:
            await connection.send(WyomingEvent("detect", {"names": [self._wakeword.keyword_name]}))
            await connection.send(
                WyomingEvent(
                    "audio-start",
                    {
                        "rate": self._audio.sample_rate,
                        "width": self._audio.sample_width,
                        "channels": self._audio.input_channels,
                    },
                )
            )
            receive_task = asyncio.create_task(connection.receive())
            async with AlsaChunkSource(self._audio) as source:
                async for chunk in source.iter_chunks():
                    await connection.send(
                        WyomingEvent(
                            "audio-chunk",
                            {
                                "rate": self._audio.sample_rate,
                                "width": self._audio.sample_width,
                                "channels": self._audio.input_channels,
                            },
                            payload=chunk,
                        )
                    )
                    if receive_task.done():
                        break

            await connection.send(WyomingEvent("audio-stop"))
            event = await receive_task
            if event.type != "detection":
                raise RuntimeError(f"Wake word was not detected, received {event.type!r}")
            return WakeDetection(
                name=str((event.data or {}).get("name", self._wakeword.keyword_name)),
                timestamp_ms=(event.data or {}).get("timestamp"),
            )
        finally:
            await connection.close()
