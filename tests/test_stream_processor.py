
from fractions import Fraction

import av
import pytest

from qsor_stream_server.protocol.qsp import Packet, PacketType
from qsor_stream_server.video.stream_processor import VideoStreamProcessor


def create_h264_config() -> bytes:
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

    frame = av.VideoFrame(64, 64, "yuv420p")
    frame.planes[0].update(bytes([80]) * (64 * 64))
    frame.planes[1].update(bytes([128]) * (32 * 32))
    frame.planes[2].update(bytes([128]) * (32 * 32))

    packets = encoder.encode(frame)
    assert packets

    nal_units = []

    for packet in packets:
        data = bytes(packet)
        parts = data.split(b"\x00\x00\x00\x01")
        nal_units.extend(part for part in parts[1:] if part)

    sps = next(unit for unit in nal_units if unit[0] & 0x1F == 7)
    pps = next(unit for unit in nal_units if unit[0] & 0x1F == 8)

    return (
        b"\x00\x00\x00\x01" + sps
        + b"\x00\x00\x00\x01" + pps
    )


def test_processor_initial_state():
    processor = VideoStreamProcessor()

    assert not processor.is_configured
    assert processor.frames_decoded == 0


def test_processor_configures_decoder():
    processor = VideoStreamProcessor()

    processor.process(
        Packet(
            packet_type=PacketType.CODEC_CONFIG,
            payload=create_h264_config(),
        )
    )

    assert processor.is_configured


def test_processor_rejects_frame_before_configuration():
    processor = VideoStreamProcessor()

    with pytest.raises(RuntimeError):
        processor.process(
            Packet(
                packet_type=PacketType.VIDEO_FRAME,
                payload=b"\x00\x00\x00\x01\x65\x88",
                pts_us=0,
            )
        )


def test_processor_rejects_invalid_configuration():
    processor = VideoStreamProcessor()

    with pytest.raises(ValueError):
        processor.process(
            Packet(
                packet_type=PacketType.CODEC_CONFIG,
                payload=b"invalid",
            )
        )


def test_processor_reset():
    processor = VideoStreamProcessor()

    processor.process(
        Packet(
            packet_type=PacketType.CODEC_CONFIG,
            payload=create_h264_config(),
        )
    )

    processor.reset()

    assert not processor.is_configured
    assert processor.frames_decoded == 0


def test_processor_stream_end_resets_decoder():
    processor = VideoStreamProcessor()

    processor.process(
        Packet(
            packet_type=PacketType.CODEC_CONFIG,
            payload=create_h264_config(),
        )
    )

    processor.process(
        Packet(packet_type=PacketType.STREAM_END)
    )

    assert not processor.is_configured
