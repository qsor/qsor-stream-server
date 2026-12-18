from fractions import Fraction
import re

import av

from qsor_stream_server.video.h264_decoder import (
    H264Decoder,
    ANNEX_B_START_CODE,
)


START_CODE_PATTERN = re.compile(b"\x00\x00(?:\x00)?\x01")


def split_nal_units(data: bytes) -> list[bytes]:
    parts = START_CODE_PATTERN.split(data)
    return [part for part in parts if part]


def to_annex_b(nal_units: list[bytes]) -> bytes:
    return b"".join(
        ANNEX_B_START_CODE + unit
        for unit in nal_units
    )


def create_test_stream():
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

    packets = []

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

        packets.extend(encoder.encode(frame))

    packets.extend(encoder.encode(None))

    return packets


def test_real_h264_encoding_and_decoding():
    encoded_packets = create_test_stream()

    assert encoded_packets

    all_nal_units = []

    for packet in encoded_packets:
        all_nal_units.extend(
            split_nal_units(bytes(packet))
        )

    sps_units = [
        unit for unit in all_nal_units
        if unit[0] & 0x1F == 7
    ]

    pps_units = [
        unit for unit in all_nal_units
        if unit[0] & 0x1F == 8
    ]

    assert sps_units
    assert pps_units

    config_payload = to_annex_b([
        sps_units[0],
        pps_units[0],
    ])

    decoder = H264Decoder()
    decoder.configure(config_payload)

    assert decoder.is_configured

    decoded_frames = []

    for index, packet in enumerate(encoded_packets):
        nal_units = split_nal_units(bytes(packet))
        frame_payload = to_annex_b(nal_units)

        decoded_frames.extend(
            decoder.decode(
                frame_payload,
                pts_us=index * 33333,
            )
        )

    decoded_frames.extend(decoder.flush())

    assert len(decoded_frames) == 5

    for frame in decoded_frames:
        assert frame.width == 64
        assert frame.height == 64
        assert frame.format.name == "yuv420p"