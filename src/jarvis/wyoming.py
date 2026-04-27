from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import asyncio
import json


def parse_tcp_uri(uri: str) -> tuple[str, int]:
    if not uri.startswith("tcp://"):
        raise ValueError(f"Only tcp:// URIs are supported, got: {uri}")
    host_port = uri.removeprefix("tcp://")
    host, _, port = host_port.rpartition(":")
    if not host or not port:
        raise ValueError(f"Invalid TCP URI: {uri}")
    return host, int(port)


@dataclass(slots=True)
class WyomingEvent:
    type: str
    data: dict[str, Any] | None = None
    payload: bytes = b""
    extra_data: dict[str, Any] | None = None


class WyomingConnection:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader = reader
        self._writer = writer

    async def send(self, event: WyomingEvent) -> None:
        header: dict[str, Any] = {"type": event.type}
        if event.data:
            header["data"] = event.data
        if event.extra_data:
            encoded_extra = json.dumps(event.extra_data, ensure_ascii=True).encode("utf-8")
            header["data_length"] = len(encoded_extra)
        else:
            encoded_extra = b""
        if event.payload:
            header["payload_length"] = len(event.payload)
        header_bytes = json.dumps(header, ensure_ascii=True).encode("utf-8") + b"\n"
        self._writer.write(header_bytes)
        if encoded_extra:
            self._writer.write(encoded_extra)
        if event.payload:
            self._writer.write(event.payload)
        await self._writer.drain()

    async def receive(self) -> WyomingEvent:
        raw_header = await self._reader.readline()
        if not raw_header:
            raise ConnectionError("Wyoming connection closed.")
        header = json.loads(raw_header.decode("utf-8"))
        data = dict(header.get("data") or {})
        extra_data = None
        data_length = int(header.get("data_length", 0) or 0)
        if data_length:
            extra_blob = await self._reader.readexactly(data_length)
            extra_data = json.loads(extra_blob.decode("utf-8"))
            data.update(extra_data)
        payload_length = int(header.get("payload_length", 0) or 0)
        payload = await self._reader.readexactly(payload_length) if payload_length else b""
        return WyomingEvent(type=str(header["type"]), data=data or None, payload=payload, extra_data=extra_data)

    async def close(self) -> None:
        self._writer.close()
        await self._writer.wait_closed()


class WyomingClient:
    def __init__(self, uri: str) -> None:
        self._uri = uri

    async def connect(self) -> WyomingConnection:
        host, port = parse_tcp_uri(self._uri)
        reader, writer = await asyncio.open_connection(host, port)
        return WyomingConnection(reader, writer)
