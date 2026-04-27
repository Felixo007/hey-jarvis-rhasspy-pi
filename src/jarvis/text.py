from __future__ import annotations

from collections.abc import AsyncIterator


def build_prompt(system_prompt: str, question: str, answer_style: str) -> str:
    return (
        f"{system_prompt}\n\n"
        f"Antwortstil: {answer_style}.\n"
        "Antworte ohne Vorrede und ohne Aufzaehlungen, wenn es nicht noetig ist.\n\n"
        f"Frage: {question}\n"
        "Antwort:"
    )


async def sentence_stream(char_stream: AsyncIterator[str]) -> AsyncIterator[str]:
    buffer: list[str] = []
    async for chunk in char_stream:
        if not chunk:
            continue
        buffer.append(chunk)
        joined = "".join(buffer)
        if joined.rstrip().endswith((".", "!", "?", "\n")):
            sentence = joined.strip()
            if sentence:
                yield sentence
            buffer.clear()

    remainder = "".join(buffer).strip()
    if remainder:
        yield remainder
