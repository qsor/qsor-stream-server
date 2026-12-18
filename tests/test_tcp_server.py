import socket
import threading
import time

import pytest

from qsor_stream_server.network.tcp_server import TCPReceiver
from qsor_stream_server.protocol.qsp import (
    Packet,
    PacketType,
    PacketFlags,
    write_packet,
)


def get_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(condition, timeout=3.0):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if condition():
            return True

        time.sleep(0.01)

    return False


def test_receiver_starts_and_stops():
    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
    )

    receiver.start()

    try:
        assert receiver.is_running
    finally:
        receiver.stop()

    assert not receiver.is_running


def test_receiver_accepts_client():
    connected = threading.Event()

    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
        on_client_connected=lambda address: connected.set(),
    )

    receiver.start()

    try:
        with socket.create_connection(
            ("127.0.0.1", receiver.port),
            timeout=2,
        ):
            assert connected.wait(timeout=2)

    finally:
        receiver.stop()


def test_receiver_receives_packet():
    received_packets = []
    packet_received = threading.Event()

    def on_packet(packet):
        received_packets.append(packet)
        packet_received.set()

    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
        on_packet=on_packet,
    )

    receiver.start()

    try:
        with socket.create_connection(
            ("127.0.0.1", receiver.port),
            timeout=2,
        ) as client:
            original = Packet(
                packet_type=PacketType.VIDEO_FRAME,
                payload=b"test-frame",
                flags=PacketFlags.KEYFRAME,
                pts_us=123456,
            )

            write_packet(client, original)

            assert packet_received.wait(timeout=2)
            assert received_packets == [original]

    finally:
        receiver.stop()


def test_receiver_disconnect_callback():
    disconnected = threading.Event()

    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
        on_client_disconnected=lambda: disconnected.set(),
    )

    receiver.start()

    try:
        with socket.create_connection(
            ("127.0.0.1", receiver.port),
            timeout=2,
        ):
            assert wait_for(
                lambda: receiver._client_socket is not None
            )

        assert disconnected.wait(timeout=2)

    finally:
        receiver.stop()


def test_receiver_rejects_duplicate_start():
    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
    )

    receiver.start()

    try:
        with pytest.raises(RuntimeError):
            receiver.start()

    finally:
        receiver.stop()


def test_receiver_can_restart():
    receiver = TCPReceiver(
        host="127.0.0.1",
        port=get_free_port(),
    )

    receiver.start()
    receiver.stop()

    receiver.start()

    try:
        assert receiver.is_running
    finally:
        receiver.stop()