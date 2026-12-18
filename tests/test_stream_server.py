
import socket
import time
from fractions import Fraction

import av

from qsor_stream_server.protocol.qsp import (
    Packet,
    PacketType,
    write_packet,
)
from qsor_stream_server.video.stream_server import VideoStreamServer

from test_stream_processor import create_h264_config


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if predicate():
            return True

        time.sleep(0.01)

    return predicate()


def create_h264_stream():
    """Create five real H.264 frames and extract SPS/PPS."""

    encoder = av.CodecContext.create("libx264", "w")

    encoder.width = 64
    encoder.height = 64
    encoder.pix_fmt = "yuv420p"
    encoder.time_base = Fraction(1, 30)
    encoder.framerate = Fraction(30, 1)
    encoder.options = {
        "preset": "ultrafast",
        "tune": "zerolatency",
        "x264-params": "repeat-headers=1:annexb=1",
    }

    encoder.open()

    encoded_packets = []

    for index in range(5):
        frame = av.VideoFrame(64, 64, "yuv420p")

        frame.planes[0].update(
            bytes([index * 30]) * (64 * 64)
        )
        frame.planes[1].update(
            bytes([128]) * (32 * 32)
        )
        frame.planes[2].update(
            bytes([128]) * (32 * 32)
        )

        frame.pts = index
        frame.time_base = Fraction(1, 30)

        encoded_packets.extend(encoder.encode(frame))

    encoded_packets.extend(encoder.encode(None))

    start_code = b"\x00\x00\x00\x01"
    all_nal_units = []

    for packet in encoded_packets:
        parts = bytes(packet).split(start_code)
        all_nal_units.extend(
            part for part in parts[1:] if part
        )

    sps = next(
        unit for unit in all_nal_units
        if unit[0] & 0x1F == 7
    )
    pps = next(
        unit for unit in all_nal_units
        if unit[0] & 0x1F == 8
    )

    config = start_code + sps + start_code + pps

    return config, encoded_packets


def test_server_starts_and_stops():
    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
    )

    server.start()

    assert server.is_running

    server.stop()

    assert not server.is_running
    assert not server.is_configured


def test_server_receives_client_connection():
    connected = []

    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
        on_client_connected=connected.append,
    )

    server.start()

    client = socket.create_connection(
        ("127.0.0.1", server.receiver.port),
        timeout=2,
    )

    try:
        assert wait_until(lambda: len(connected) == 1)
        assert connected[0][0] == "127.0.0.1"
    finally:
        client.close()
        server.stop()


def test_server_processes_codec_configuration():
    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
    )

    server.start()

    client = socket.create_connection(
        ("127.0.0.1", server.receiver.port),
        timeout=2,
    )

    try:
        write_packet(
            client,
            Packet(
                packet_type=PacketType.CODEC_CONFIG,
                payload=create_h264_config(),
            ),
        )

        assert wait_until(lambda: server.is_configured)
    finally:
        client.close()
        server.stop()


def test_server_resets_processor_on_disconnect():
    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
    )

    server.start()

    client = socket.create_connection(
        ("127.0.0.1", server.receiver.port),
        timeout=2,
    )

    write_packet(
        client,
        Packet(
            packet_type=PacketType.CODEC_CONFIG,
            payload=create_h264_config(),
        ),
    )

    assert wait_until(lambda: server.is_configured)

    client.close()

    assert wait_until(lambda: not server.is_configured)

    server.stop()


def test_server_can_restart():
    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
    )

    server.start()
    assert server.is_running

    server.stop()
    assert not server.is_running

    server.start()
    assert server.is_running

    server.stop()


def test_server_receives_and_decodes_real_video():
    decoded_frames = []

    config, encoded_packets = create_h264_stream()

    server = VideoStreamServer(
        host="127.0.0.1",
        port=get_free_port(),
        on_frame=decoded_frames.append,
    )

    server.start()

    client = socket.create_connection(
        ("127.0.0.1", server.receiver.port),
        timeout=2,
    )

    try:
        write_packet(
            client,
            Packet(
                packet_type=PacketType.CODEC_CONFIG,
                payload=config,
            ),
        )

        assert wait_until(lambda: server.is_configured)

        for index, encoded_packet in enumerate(encoded_packets):
            write_packet(
                client,
                Packet(
                    packet_type=PacketType.VIDEO_FRAME,
                    payload=bytes(encoded_packet),
                    pts_us=index * 33333,
                ),
            )

        write_packet(
            client,
            Packet(packet_type=PacketType.STREAM_END),
        )

        assert wait_until(
            lambda: len(decoded_frames) == 5
        )

        assert server.frames_decoded == 5

        for frame in decoded_frames:
            assert frame.width == 64
            assert frame.height == 64
            assert frame.format.name == "yuv420p"

    finally:
        client.close()
        server.stop()
