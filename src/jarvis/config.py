from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import tomllib


def _resolve_path(base_dir: Path, value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()


def _section(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"Section '{key}' must be a table.")
    return value


@dataclass(slots=True)
class AudioConfig:
    input_device: str = "default"
    output_device: str = "default"
    sample_rate: int = 16000
    input_channels: int = 1
    sample_width: int = 2
    beep_path: Path = Path("assets/beep.wav")
    capture_chunk_ms: int = 30
    record_command: str = "arecord -q -D {device} -r {rate} -c {channels} -f S16_LE -t raw"
    playback_command: str = "aplay -q -D {device} -r {rate} -c {channels} -f S16_LE -t raw"


@dataclass(slots=True)
class WakeWordConfig:
    engine: str = "openwakeword"
    uri: str = "tcp://127.0.0.1:10400"
    keyword_name: str = "hey_jarvis"
    model_path: Path = Path("models/wakeword/hey_jarvis.tflite")
    threshold: float = 0.55
    cooldown_seconds: float = 3.0


@dataclass(slots=True)
class AsrConfig:
    backend: str = "wyoming-whisper"
    uri: str = "tcp://127.0.0.1:10300"
    language: str = "de"
    model_name: str = "base"
    model_path: Path = Path("models/whisper/ggml-base.bin")
    vad_backend: str = "webrtcvad"
    vad_sensitivity: int = 2
    min_silence_ms: int = 800
    min_speech_ms: int = 240
    max_speech_seconds: int = 12
    energy_threshold: int = 240


@dataclass(slots=True)
class LlmProfile:
    repo: str
    model_file: str
    label: str
    system_prompt: str


@dataclass(slots=True)
class LlmConfig:
    backend: str = "litert-lm"
    cli_command: str = "litert-lm"
    command_template: str = "{cli} run --from-huggingface-repo={repo} {model_file} --prompt={prompt}"
    default_profile: str = "fast"
    max_tokens: int = 192
    temperature: float = 0.2
    answer_style: str = "kurz"
    profiles: dict[str, LlmProfile] = field(default_factory=dict)


@dataclass(slots=True)
class TtsConfig:
    backend: str = "wyoming-piper"
    uri: str = "tcp://127.0.0.1:10200"
    voice_name: str = "de_DE-thorsten-medium"
    volume: float = 1.0
    speed: float = 1.0
    output_rate: int = 22050


@dataclass(slots=True)
class RuntimeConfig:
    suppress_wake_during_tts: bool = True
    log_level: str = "INFO"
    no_speech_timeout_seconds: float = 8.0


@dataclass(slots=True)
class PathsConfig:
    data_dir: Path = Path("data")
    models_dir: Path = Path("models")
    logs_dir: Path = Path("logs")
    state_dir: Path = Path("data/state")
    rhasspy_config_path: Path = Path("deploy/rhasspy/configuration.yaml")


@dataclass(slots=True)
class CommandsConfig:
    wakeword: str = "wyoming-openwakeword --uri tcp://0.0.0.0:10400 --custom-model-dir {models_dir}/wakeword"
    asr: str = "whisper-server --host 0.0.0.0 --port 10300 -m {asr_model_path}"
    tts: str = "python3 -m wyoming_piper --uri tcp://0.0.0.0:10200 --voice {tts_voice_name}"
    rhasspy: str = "python3 -m rhasspy3_http_api --config {rhasspy_config_path}"


@dataclass(slots=True)
class JarvisConfig:
    source_path: Path
    audio: AudioConfig
    wakeword: WakeWordConfig
    asr: AsrConfig
    llm: LlmConfig
    tts: TtsConfig
    runtime: RuntimeConfig
    paths: PathsConfig
    commands: CommandsConfig

    @property
    def base_dir(self) -> Path:
        return self.source_path.parent.resolve()

    def ensure_directories(self) -> None:
        for path in (self.paths.data_dir, self.paths.logs_dir, self.paths.state_dir):
            path.mkdir(parents=True, exist_ok=True)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.audio.capture_chunk_ms not in {10, 20, 30}:
            errors.append("audio.capture_chunk_ms must be 10, 20 or 30 for VAD compatibility.")
        if self.asr.min_silence_ms <= 0:
            errors.append("asr.min_silence_ms must be > 0.")
        if self.asr.max_speech_seconds <= 0:
            errors.append("asr.max_speech_seconds must be > 0.")
        if self.llm.default_profile not in self.llm.profiles:
            errors.append(f"llm.default_profile '{self.llm.default_profile}' is not defined.")
        if self.wakeword.threshold <= 0 or self.wakeword.threshold > 1:
            errors.append("wakeword.threshold must be between 0 and 1.")
        return errors

    def render_context(self) -> dict[str, str]:
        return {
            "models_dir": str(self.paths.models_dir),
            "data_dir": str(self.paths.data_dir),
            "logs_dir": str(self.paths.logs_dir),
            "state_dir": str(self.paths.state_dir),
            "rhasspy_config_path": str(self.paths.rhasspy_config_path),
            "wakeword_model_path": str(self.wakeword.model_path),
            "asr_model_path": str(self.asr.model_path),
            "tts_voice_name": self.tts.voice_name,
        }


_AUDIO_DEFAULTS = AudioConfig()
_COMMANDS_DEFAULTS = CommandsConfig()


def load_config(path: str | Path) -> JarvisConfig:
    config_path = Path(path).resolve()
    with config_path.open("rb") as handle:
        raw = tomllib.load(handle)

    base_dir = config_path.parent
    audio_raw = _section(raw, "audio")
    wake_raw = _section(raw, "wakeword")
    asr_raw = _section(raw, "asr")
    llm_raw = _section(raw, "llm")
    tts_raw = _section(raw, "tts")
    runtime_raw = _section(raw, "runtime")
    paths_raw = _section(raw, "paths")
    commands_raw = _section(raw, "commands")

    profiles_raw = _section(llm_raw, "profiles")
    profiles: dict[str, LlmProfile] = {}
    for name, profile in profiles_raw.items():
        if not isinstance(profile, dict):
            raise ValueError(f"llm.profiles.{name} must be a table.")
        profiles[name] = LlmProfile(
            repo=str(profile["repo"]),
            model_file=str(profile["model_file"]),
            label=str(profile.get("label", name)),
            system_prompt=str(profile["system_prompt"]),
        )

    return JarvisConfig(
        source_path=config_path,
        audio=AudioConfig(
            input_device=str(audio_raw.get("input_device", "default")),
            output_device=str(audio_raw.get("output_device", "default")),
            sample_rate=int(audio_raw.get("sample_rate", 16000)),
            input_channels=int(audio_raw.get("input_channels", 1)),
            sample_width=int(audio_raw.get("sample_width", 2)),
            beep_path=_resolve_path(base_dir, audio_raw.get("beep_path", "assets/beep.wav")),
            capture_chunk_ms=int(audio_raw.get("capture_chunk_ms", 30)),
            record_command=str(audio_raw.get("record_command", _AUDIO_DEFAULTS.record_command)),
            playback_command=str(audio_raw.get("playback_command", _AUDIO_DEFAULTS.playback_command)),
        ),
        wakeword=WakeWordConfig(
            engine=str(wake_raw.get("engine", "openwakeword")),
            uri=str(wake_raw.get("uri", "tcp://127.0.0.1:10400")),
            keyword_name=str(wake_raw.get("keyword_name", "hey_jarvis")),
            model_path=_resolve_path(base_dir, wake_raw.get("model_path", "models/wakeword/hey_jarvis.tflite")),
            threshold=float(wake_raw.get("threshold", 0.55)),
            cooldown_seconds=float(wake_raw.get("cooldown_seconds", 3.0)),
        ),
        asr=AsrConfig(
            backend=str(asr_raw.get("backend", "wyoming-whisper")),
            uri=str(asr_raw.get("uri", "tcp://127.0.0.1:10300")),
            language=str(asr_raw.get("language", "de")),
            model_name=str(asr_raw.get("model_name", "base")),
            model_path=_resolve_path(base_dir, asr_raw.get("model_path", "models/whisper/ggml-base.bin")),
            vad_backend=str(asr_raw.get("vad_backend", "webrtcvad")),
            vad_sensitivity=int(asr_raw.get("vad_sensitivity", 2)),
            min_silence_ms=int(asr_raw.get("min_silence_ms", 800)),
            min_speech_ms=int(asr_raw.get("min_speech_ms", 240)),
            max_speech_seconds=int(asr_raw.get("max_speech_seconds", 12)),
            energy_threshold=int(asr_raw.get("energy_threshold", 240)),
        ),
        llm=LlmConfig(
            backend=str(llm_raw.get("backend", "litert-lm")),
            cli_command=str(llm_raw.get("cli_command", "litert-lm")),
            command_template=str(llm_raw.get("command_template", "{cli} run --from-huggingface-repo={repo} {model_file} --prompt={prompt}")),
            default_profile=str(llm_raw.get("default_profile", "fast")),
            max_tokens=int(llm_raw.get("max_tokens", 192)),
            temperature=float(llm_raw.get("temperature", 0.2)),
            answer_style=str(llm_raw.get("answer_style", "kurz")),
            profiles=profiles,
        ),
        tts=TtsConfig(
            backend=str(tts_raw.get("backend", "wyoming-piper")),
            uri=str(tts_raw.get("uri", "tcp://127.0.0.1:10200")),
            voice_name=str(tts_raw.get("voice_name", "de_DE-thorsten-medium")),
            volume=float(tts_raw.get("volume", 1.0)),
            speed=float(tts_raw.get("speed", 1.0)),
            output_rate=int(tts_raw.get("output_rate", 22050)),
        ),
        runtime=RuntimeConfig(
            suppress_wake_during_tts=bool(runtime_raw.get("suppress_wake_during_tts", True)),
            log_level=str(runtime_raw.get("log_level", "INFO")),
            no_speech_timeout_seconds=float(runtime_raw.get("no_speech_timeout_seconds", 8.0)),
        ),
        paths=PathsConfig(
            data_dir=_resolve_path(base_dir, paths_raw.get("data_dir", "data")),
            models_dir=_resolve_path(base_dir, paths_raw.get("models_dir", "models")),
            logs_dir=_resolve_path(base_dir, paths_raw.get("logs_dir", "logs")),
            state_dir=_resolve_path(base_dir, paths_raw.get("state_dir", "data/state")),
            rhasspy_config_path=_resolve_path(base_dir, paths_raw.get("rhasspy_config_path", "deploy/rhasspy/configuration.yaml")),
        ),
        commands=CommandsConfig(
            wakeword=str(commands_raw.get("wakeword", _COMMANDS_DEFAULTS.wakeword)),
            asr=str(commands_raw.get("asr", _COMMANDS_DEFAULTS.asr)),
            tts=str(commands_raw.get("tts", _COMMANDS_DEFAULTS.tts)),
            rhasspy=str(commands_raw.get("rhasspy", _COMMANDS_DEFAULTS.rhasspy)),
        ),
    )
