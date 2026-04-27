from __future__ import annotations

from dataclasses import dataclass
import asyncio
import contextlib
import logging

from jarvis.config import JarvisConfig
from jarvis.llm import LiteRtLmChatModel
from jarvis.text import sentence_stream
from jarvis.wyoming import WyomingConnection, WyomingEvent


@dataclass(slots=True)
class HandleServerConfig:
    host: str = "127.0.0.1"
    port: int = 10500


class WyomingHandleServer:
    def __init__(self, config: JarvisConfig, server_config: HandleServerConfig | None = None) -> None:
        self._config = config
        self._server_config = server_config or HandleServerConfig()
        self._chat_model = LiteRtLmChatModel(config.llm)
        self._logger = logging.getLogger("jarvis.handle_server")

    async def run_forever(self) -> None:
        server = await asyncio.start_server(self._handle_client, self._server_config.host, self._server_config.port)
        async with server:
            await server.serve_forever()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        connection = WyomingConnection(reader, writer)
        try:
            while True:
                event = await connection.receive()
                if event.type == "describe":
                    await connection.send(WyomingEvent("info", {"handle": [{"name": "jarvis_local"}]}))
                elif event.type == "transcript":
                    await self._handle_transcript(connection, str((event.data or {}).get("text", "")))
                else:
                    self._logger.debug("Ignoring unsupported event type: %s", event.type)
        except ConnectionError:
            return
        finally:
            with contextlib.suppress(Exception):
                await connection.close()

    async def _handle_transcript(self, connection: WyomingConnection, text: str) -> None:
        await connection.send(WyomingEvent("handled-start"))
        collected: list[str] = []
        async for sentence in sentence_stream(self._chat_model.generate(text)):
            if not sentence:
                continue
            collected.append(sentence)
            await connection.send(WyomingEvent("handled-chunk", {"text": sentence}))
        full_response = " ".join(collected).strip()
        await connection.send(WyomingEvent("handled", {"text": full_response}))
        await connection.send(WyomingEvent("handled-stop"))
