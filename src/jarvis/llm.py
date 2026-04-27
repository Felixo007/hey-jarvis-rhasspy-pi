from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
import asyncio
import contextlib
import json
import shlex

from jarvis.config import LlmConfig, LlmProfile
from jarvis.text import build_prompt


class ChatModel(ABC):
    @abstractmethod
    async def generate(self, question: str) -> AsyncIterator[str]:
        raise NotImplementedError

    async def complete_text(self, question: str) -> str:
        chunks: list[str] = []
        async for chunk in self.generate(question):
            chunks.append(chunk)
        return "".join(chunks).strip()


class MockChatModel(ChatModel):
    def __init__(self, answer: str) -> None:
        self._answer = answer

    async def generate(self, question: str) -> AsyncIterator[str]:
        for char in self._answer:
            yield char
            await asyncio.sleep(0)


class LiteRtLmChatModel(ChatModel):
    def __init__(self, config: LlmConfig) -> None:
        self._config = config
        self._profile: LlmProfile = config.profiles[config.default_profile]

    def set_profile(self, profile_name: str) -> None:
        self._profile = self._config.profiles[profile_name]

    def _command(self, prompt: str) -> str:
        prompt_json = json.dumps(prompt, ensure_ascii=False)
        return self._config.command_template.format(
            cli=shlex.quote(self._config.cli_command),
            repo=shlex.quote(self._profile.repo),
            model_file=shlex.quote(self._profile.model_file),
            prompt=prompt_json,
            max_tokens=self._config.max_tokens,
            temperature=self._config.temperature,
        )

    async def generate(self, question: str) -> AsyncIterator[str]:
        prompt = build_prompt(self._profile.system_prompt, question, self._config.answer_style)
        command = self._command(prompt)
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stderr_task = asyncio.create_task(process.stderr.read()) if process.stderr is not None else None
        try:
            if process.stdout is None:
                raise RuntimeError("LLM process does not expose stdout.")
            while True:
                chunk = await process.stdout.read(64)
                if not chunk:
                    break
                yield chunk.decode("utf-8", errors="ignore")
            return_code = await process.wait()
            if return_code != 0:
                stderr_output = b""
                if stderr_task is not None:
                    stderr_output = await stderr_task
                raise RuntimeError(f"LiteRT-LM command failed with exit code {return_code}: {stderr_output.decode('utf-8', errors='ignore')}")
        finally:
            if stderr_task is not None:
                with contextlib.suppress(asyncio.CancelledError):
                    if not stderr_task.done():
                        stderr_task.cancel()
