from __future__ import annotations

from dataclasses import dataclass, field
import platform
import shlex
import shutil

from jarvis.config import JarvisConfig


@dataclass(slots=True)
class CheckReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _check_binary(command: str) -> str | None:
    try:
        parts = shlex.split(command)
    except ValueError:
        return "Command cannot be parsed."
    if not parts:
        return "Command is empty."
    if shutil.which(parts[0]) is None:
        return f"Binary not found: {parts[0]}"
    return None


def run_checks(config: JarvisConfig) -> CheckReport:
    errors = config.validate()
    warnings: list[str] = []

    if platform.system() != "Linux":
        warnings.append("Audio capture and playback commands are intended for Linux/Raspberry Pi.")

    for path_name, path in (
        ("audio.beep_path", config.audio.beep_path),
        ("wakeword.model_path", config.wakeword.model_path),
    ):
        if not path.exists():
            warnings.append(f"{path_name} does not exist yet: {path}")

    if not config.asr.model_path.exists():
        warnings.append(f"asr.model_path does not exist yet: {config.asr.model_path}")

    commands = {
        "audio.record_command": config.audio.record_command.format(
            device=config.audio.input_device,
            rate=config.audio.sample_rate,
            channels=config.audio.input_channels,
        ),
        "audio.playback_command": config.audio.playback_command.format(
            device=config.audio.output_device,
            rate=config.audio.sample_rate,
            channels=config.audio.input_channels,
        ),
        "commands.wakeword": config.commands.wakeword.format(**config.render_context()),
        "commands.asr": config.commands.asr.format(**config.render_context()),
        "commands.tts": config.commands.tts.format(**config.render_context()),
        "llm.cli_command": config.llm.cli_command,
    }

    for name, command in commands.items():
        issue = _check_binary(command)
        if issue:
            warnings.append(f"{name}: {issue}")

    return CheckReport(ok=not errors, errors=errors, warnings=warnings)
