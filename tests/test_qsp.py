import socket
import struct

import pytest

from qsor_stream_server.protocol.qsp import (
    MAGIC,
    VERSION,
    HEADER_SIZE,
    Packet,
    PacketType,
    PacketFlags,
    encode_header,
    encode_packet,
    decode_header,
    read_packet,
    write_packet,
)


def make_header(
    magic=MAGIC,
    version=VERSION,
    packet_type=PacketType.VIDEO_FRAME,
    flags=PacketFlags.NONE,
    payload_size=0,
    pts_us=0,
):
    return struct.pack(
        "!4sBBHIQ",
        magic,
        version,
        int(packet_type),
        int(flags),
        payload_size,
        pts_us,
    )


def test_header_size():
    assert HEADER_SIZE == 20


def test_encode_header_size():
    packet = Packet(
        packet_type=PacketType.VIDEO_FRAME,
        payload=b"test",
        pts_us=123456,
    )

    header = encode_header(packet)

    assert len(header) == 20


def test_packet_roundtrip():
    original = Packet(
        packet_type=PacketType.VIDEO_FRAME,
        payload=b"\x00\x00\x00\x01\x65test",
        flags=PacketFlags.KEYFRAME,
        pts_us=123456789,
    )

    encoded = encode_packet(original)

    packet_type, flags, payload_size, pts_us = decode_header(
        encoded[:HEADER_SIZE]
    )

    assert packet_type == original.packet_type
    assert flags == original.flags
    assert payload_size == len(original.payload)
    assert pts_us == original.pts_us
    assert encoded[HEADER_SIZE:] == original.payload


def test_codec_config_packet():
    packet = Packet(
        packet_type=PacketType.CODEC_CONFIG,
        payload=b"SPS PPS",
    )

    encoded = encode_packet(packet)

    assert len(encoded) == HEADER_SIZE + len(packet.payload)


def test_stream_end_packet():
    packet = Packet(
        packet_type=PacketType.STREAM_END,
    )

    encoded = encode_packet(packet)

    assert len(encoded) == HEADER_SIZE


def test_decode_invalid_magic():
    header = make_header(magic=b"FAIL")

    with pytest.raises(ValueError):
        decode_header(header)


def test_decode_invalid_version():
    header = make_header(version=99)

    with pytest.raises(ValueError):
        decode_header(header)


def test_decode_invalid_packet_type():
    header = make_header(packet_type=99)

    with pytest.raises(ValueError):
        decode_header(header)


def test_decode_invalid_flags():
    header = make_header(flags=0x0002)

    with pytest.raises(ValueError):
        decode_header(header)


def test_decode_oversized_payload():
    header = make_header(payload_size=64 * 1024 * 1024 + 1)

    with pytest.raises(ValueError):
        decode_header(header)


def test_decode_incomplete_header():
    with pytest.raises(ValueError):
        decode_header(b"QSOR")


def test_tcp_packet_transfer():
    sender, receiver = socket.socketpair()

    try:
        original = Packet(
            packet_type=PacketType.VIDEO_FRAME,
            payload=b"test video frame",
            flags=PacketFlags.KEYFRAME,
            pts_us=987654321,
        )

        write_packet(sender, original)
        received = read_packet(receiver)

        assert received == original

    finally:
        sender.close()
        receiver.close()


def test_tcp_empty_connection_returns_none():
    sender, receiver = socket.socketpair()

    try:
        sender.close()

        assert read_packet(receiver) is None

    finally:
        receiver.close()


def test_tcp_incomplete_header():
    sender, receiver = socket.socketpair()

    try:
        sender.sendall(b"QSOR")
        sender.close()

        with pytest.raises(ConnectionError):
            read_packet(receiver)

    finally:
        receiver.close()


def test_tcp_incomplete_payload():
    sender, receiver = socket.socketpair()

    try:
        header = make_header(
            packet_type=PacketType.VIDEO_FRAME,
            payload_size=10,
        )

        sender.sendall(header + b"abc")
        sender.close()

        with pytest.raises(ConnectionError):
            read_packet(receiver)

    finally:
        receiver.close()