
"""QSP v1: binary packet protocol for Qsor Stream."""

from __future__ import annotations

import socket
import struct
from dataclasses import dataclass
from enum import IntEnum, IntFlag


MAGIC = b"QSOR"
VERSION = 1

# magic(4) + version(1) + type(1) + flags(2) + payload_length(4) + pts(8)
HEADER_FORMAT = "!4sBBHIQ"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

MAX_PAYLOAD_SIZE = 64 * 1024 * 1024


class PacketType(IntEnum):
    CODEC_CONFIG = 0x01
    VIDEO_FRAME = 0x02
    STREAM_END = 0x03


class PacketFlags(IntFlag):
    NONE = 0x0000
    KEYFRAME = 0x0001


@dataclass(frozen=True, slots=True)
class Packet:
    packet_type: PacketType
    payload: bytes = b""
    flags: PacketFlags = PacketFlags.NONE
    pts_us: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.payload, bytes):
            raise TypeError("payload must be bytes")

        if len(self.payload) > MAX_PAYLOAD_SIZE:
            raise ValueError("payload exceeds maximum size")

        if not 0 <= self.pts_us <= 0xFFFFFFFFFFFFFFFF:
            raise ValueError("pts_us is outside uint64 range")

        if not 0 <= int(self.flags) <= 0xFFFF:
            raise ValueError("flags are outside uint16 range")


def encode_header(packet: Packet) -> bytes:
    """Encode a packet header into exactly 20 bytes."""
    return struct.pack(
        HEADER_FORMAT,
        MAGIC,
        VERSION,
        int(packet.packet_type),
        int(packet.flags),
        len(packet.payload),
        packet.pts_us,
    )


def encode_packet(packet: Packet) -> bytes:
    """Encode a complete QSP packet."""
    return encode_header(packet) + packet.payload


def decode_header(data: bytes) -> tuple[PacketType, PacketFlags, int, int]:
    """Decode a 20-byte header."""
    if len(data) != HEADER_SIZE:
        raise ValueError(
            f"Header must be exactly {HEADER_SIZE} bytes"
        )

    magic, version, packet_type, flags, payload_size, pts_us = (
        struct.unpack(HEADER_FORMAT, data)
    )

    if magic != MAGIC:
        raise ValueError("Invalid QSP magic")

    if version != VERSION:
        raise ValueError(f"Unsupported QSP version: {version}")

    try:
        decoded_type = PacketType(packet_type)
    except ValueError as exc:
        raise ValueError(
            f"Unknown packet type: {packet_type}"
        ) from exc

    if flags & ~int(PacketFlags.KEYFRAME):
        raise ValueError(f"Unknown packet flags: 0x{flags:04x}")

    if payload_size > MAX_PAYLOAD_SIZE:
        raise ValueError("Payload exceeds maximum size")

    return (
        decoded_type,
        PacketFlags(flags),
        payload_size,
        pts_us,
    )


def recv_exact(
    connection: socket.socket,
    size: int,
    *,
    allow_initial_eof: bool = False,
) -> bytes | None:
    """Receive exactly size bytes from a TCP socket."""
    if size < 0:
        raise ValueError("size cannot be negative")

    chunks = bytearray()

    while len(chunks) < size:
        chunk = connection.recv(size - len(chunks))

        if not chunk:
            if allow_initial_eof and not chunks:
                return None

            raise ConnectionError(
                f"Connection closed after {len(chunks)} of {size} bytes"
            )

        chunks.extend(chunk)

    return bytes(chunks)


def read_packet(connection: socket.socket) -> Packet | None:
    """
    Read one complete QSP packet.

    Returns None when the connection closes cleanly before
    the next packet begins.
    """
    header = recv_exact(
        connection,
        HEADER_SIZE,
        allow_initial_eof=True,
    )

    if header is None:
        return None

    packet_type, flags, payload_size, pts_us = decode_header(header)

    payload = recv_exact(connection, payload_size)

    if payload is None:
        raise ConnectionError("Connection closed while reading payload")

    return Packet(
        packet_type=packet_type,
        payload=payload,
        flags=flags,
        pts_us=pts_us,
    )


def write_packet(connection: socket.socket, packet: Packet) -> None:
    """Send one complete QSP packet."""
    connection.sendall(encode_packet(packet))
