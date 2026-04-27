from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
import asyncio
import math
import struct
import wave

from jarvis.config import AsrConfig, AudioConfig, RuntimeConfig


def pcm_rms_16le(data: bytes) -> float:
    if not data:
        return 0.0
    sample_count = len(data) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack("<" + ("h" * sample_count), data[: sample_count * 2])
    squares = sum(sample * sample for sample in samples)
    return math.sqrt(squares / sample_count)


@dataclass(slots=True)
class AudioBuffer:
    pcm: bytes
    rate: int
    width: int = 2
    channels: int = 1

    @property
    def is_empty(self) -> bool:
        return not self.pcm


class AudioOutput(ABC):
    @abstractmethod
    async def play(self, audio: AudioBuffer) -> None:
        raise NotImplementedError

    @abstractmethod
    async def play_beep(self) -> None:
        raise NotImplementedError


class Recorder(ABC):
    @abstractmethod
    async def record_until_silence(self) -> AudioBuffer:
        raise NotImplementedError

    @abstractmethod
    async def calibrate(self, seconds: float) -> float:
        raise NotImplementedError


class SilenceDetector:
    def __init__(self, asr: AsrConfig, audio: AudioConfig) -> None:
        self._asr = asr
        self._audio = audio
        self._vad = None
        if asr.vad_backend == "webrtcvad":
            try:
                import webrtcvad  # type: ignore

                self._vad = webrtcvad.Vad(asr.vad_sensitivity)
            except ImportError:
                self._vad = None

    def is_speech(self, chunk: bytes) -> bool:
        if self._vad is not None:
            return bool(self._vad.is_speech(chunk, self._audio.sample_rate))
        return pcm_rms_16le(chunk) >= self._asr.energy_threshold


class AlsaChunkSource:
    def __init__(self, audio: AudioConfig) -> None:
        self._audio = audio
        self._process: asyncio.subprocess.Process | None = None
        self.chunk_bytes = int(audio.sample_rate * audio.sample_width * audio.input_channels * (audio.capture_chunk_ms / 1000))

    async def __aenter__(self) -> AlsaChunkSource:
        command = self._audio.record_command.format(
            device=self._audio.input_device,
            rate=self._audio.sample_rate,
            channels=self._audio.input_channels,
        )
        self._process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def iter_chunks(self) -> AsyncIterator[bytes]:
        if self._process is None or self._process.stdout is None:
            raise RuntimeError("Audio source is not open.")
        while True:
            chunk = await self._process.stdout.read(self.chunk_bytes)
            if not chunk:
                break
            yield chunk

    async def close(self) -> None:
        if self._process is None:
            return
        if self._process.returncode is None:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=1.0)
            except TimeoutError:
                self._process.kill()
                await self._process.wait()
        self._process = None


class AlsaAudioOutput(AudioOutput):
    def __init__(self, audio: AudioConfig) -> None:
        self._audio = audio

    async def play(self, audio: AudioBuffer) -> None:
        command = self._audio.playback_command.format(
            device=self._audio.output_device,
            rate=audio.rate,
            channels=audio.channels,
        )
        process = await asyncio.create_subprocess_shell(
            command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if process.stdin is None:
            raise RuntimeError("Playback process does not accept stdin.")
        process.stdin.write(audio.pcm)
        await process.stdin.drain()
        process.stdin.close()
        await process.wait()

    async def play_beep(self) -> None:
        beep = load_wav_file(self._audio.beep_path)
        await self.play(beep)


class AlsaRecorder(Recorder):
    def __init__(self, audio: AudioConfig, asr: AsrConfig, runtime: RuntimeConfig) -> None:
        self._audio = audio
        self._asr = asr
        self._runtime = runtime
        self._detector = SilenceDetector(asr, audio)

    async def record_until_silence(self) -> AudioBuffer:
        pre_roll_frames = max(1, 300 // self._audio.capture_chunk_ms)
        pre_roll: deque[bytes] = deque(maxlen=pre_roll_frames)
        frames: list[bytes] = []
        speech_started = False
        silence_ms = 0
        speech_ms = 0
        started_at = monotonic()

        async with AlsaChunkSource(self._audio) as source:
            async for chunk in source.iter_chunks():
                is_speech = self._detector.is_speech(chunk)
                if not speech_started:
                    pre_roll.append(chunk)
                    if is_speech:
                        speech_started = True
                        frames.extend(pre_roll)
                        speech_ms += self._audio.capture_chunk_ms
                    elif monotonic() - started_at >= self._runtime.no_speech_timeout_seconds:
                        break
                    continue

                frames.append(chunk)
                speech_ms += self._audio.capture_chunk_ms
                if is_speech:
                    silence_ms = 0
                else:
                    silence_ms += self._audio.capture_chunk_ms
                if speech_ms >= self._asr.min_speech_ms and silence_ms >= self._asr.min_silence_ms:
                    break
                if speech_ms >= self._asr.max_speech_seconds * 1000:
                    break

        return AudioBuffer(
            pcm=b"".join(frames),
            rate=self._audio.sample_rate,
            width=self._audio.sample_width,
            channels=self._audio.input_channels,
        )

    async def calibrate(self, seconds: float) -> float:
        rms_values: list[float] = []
        end_at = monotonic() + seconds
        async with AlsaChunkSource(self._audio) as source:
            async for chunk in source.iter_chunks():
                rms_values.append(pcm_rms_16le(chunk))
                if monotonic() >= end_at:
                    break
        return round(sum(rms_values) / max(1, len(rms_values)), 1)


class NullAudioOutput(AudioOutput):
    async def play(self, audio: AudioBuffer) -> None:
        return None

    async def play_beep(self) -> None:
        return None


def load_wav_file(path: str | Path) -> AudioBuffer:
    with wave.open(str(path), "rb") as handle:
        pcm = handle.readframes(handle.getnframes())
        return AudioBuffer(
            pcm=pcm,
            rate=handle.getframerate(),
            width=handle.getsampwidth(),
            channels=handle.getnchannels(),
        )
