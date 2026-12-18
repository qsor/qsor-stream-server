
import pytest

from qsor_stream_server.video.h264_decoder import (
    H264Decoder,
    ANNEX_B_START_CODE,
    ANNEX_B_START_CODE_3,
)


def test_decoder_initial_state():
    decoder = H264Decoder()

    assert not decoder.is_configured


def test_decode_without_configuration():
    decoder = H264Decoder()

    with pytest.raises(RuntimeError):
        decoder.decode(
            ANNEX_B_START_CODE + b"\x65test",
            pts_us=0,
        )


def test_configure_empty_payload():
    decoder = H264Decoder()

    with pytest.raises(ValueError):
        decoder.configure(b"")


def test_configure_without_annex_b():
    decoder = H264Decoder()

    with pytest.raises(ValueError):
        decoder.configure(b"invalid data")


def test_configure_without_sps():
    decoder = H264Decoder()

    payload = ANNEX_B_START_CODE + b"\x68\x01"

    with pytest.raises(ValueError):
        decoder.configure(payload)


def test_configure_without_pps():
    decoder = H264Decoder()

    payload = ANNEX_B_START_CODE + b"\x67\x01"

    with pytest.raises(ValueError):
        decoder.configure(payload)


def test_decode_rejects_empty_annex_b_packet_after_configuration():
    decoder = H264Decoder()

    with pytest.raises(RuntimeError):
        decoder.decode(b"", pts_us=0)


def test_reset():
    decoder = H264Decoder()

    decoder.reset()

    assert not decoder.is_configured


def test_flush_without_configuration():
    decoder = H264Decoder()

    assert decoder.flush() == []


def test_extract_nal_units_with_four_byte_start_codes():
    payload = (
        ANNEX_B_START_CODE + b"\x67\x01"
        + ANNEX_B_START_CODE + b"\x68\x02"
    )

    units = H264Decoder._extract_nal_units(payload)

    assert units == [b"\x67\x01", b"\x68\x02"]


def test_extract_nal_units_with_three_byte_start_codes():
    payload = (
        ANNEX_B_START_CODE_3 + b"\x67\x01"
        + ANNEX_B_START_CODE_3 + b"\x68\x02"
    )

    units = H264Decoder._extract_nal_units(payload)

    assert units == [b"\x67\x01", b"\x68\x02"]


def test_extract_nal_units_with_mixed_start_codes():
    payload = (
        ANNEX_B_START_CODE + b"\x67\x01"
        + ANNEX_B_START_CODE_3 + b"\x68\x02"
    )

    units = H264Decoder._extract_nal_units(payload)

    assert units == [b"\x67\x01", b"\x68\x02"]


def test_extract_nal_units_rejects_invalid_data():
    with pytest.raises(ValueError):
        H264Decoder._extract_nal_units(b"\x67\x01\x68\x02")


@pytest.mark.parametrize(
    "start_code",
    [ANNEX_B_START_CODE, ANNEX_B_START_CODE_3],
)
def test_decode_accepts_both_start_code_lengths(start_code):
    decoder = H264Decoder()

    class FakeCodec:
        def decode(self, packet):
            return []

    decoder._codec = FakeCodec()

    result = decoder.decode(
        start_code + b"\x65test",
        pts_us=1000,
    )

    assert result == []


def test_decode_rejects_invalid_start_code():
    decoder = H264Decoder()

    class FakeCodec:
        def decode(self, packet):
            return []

    decoder._codec = FakeCodec()

    with pytest.raises(ValueError, match="Annex B"):
        decoder.decode(b"invalid", pts_us=1000)
