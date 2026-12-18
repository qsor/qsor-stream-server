
"""H.264 Annex B decoder using PyAV."""

from __future__ import annotations

from fractions import Fraction

import av


ANNEX_B_START_CODE = b"\x00\x00\x00\x01"
ANNEX_B_START_CODE_3 = b"\x00\x00\x01"
ANNEX_B_START_CODES = (
    ANNEX_B_START_CODE,
    ANNEX_B_START_CODE_3,
)


class H264Decoder:
    def __init__(self) -> None:
        self._codec: av.CodecContext | None = None

    @property
    def is_configured(self) -> bool:
        return self._codec is not None

    def configure(self, payload: bytes) -> None:
        """Initialize decoder using SPS and PPS."""

        if not payload:
            raise ValueError("Codec configuration is empty")

        nal_units = self._extract_nal_units(payload)
        nal_types = [unit[0] & 0x1F for unit in nal_units]

        if 7 not in nal_types or 8 not in nal_types:
            raise ValueError(
                "Codec configuration must contain SPS and PPS"
            )

        codec = av.CodecContext.create("h264", "r")
        codec.extradata = payload

        try:
            codec.open()
        except av.error.FFmpegError as error:
            raise ValueError(
                f"Invalid H.264 codec configuration: {error}"
            ) from error

        self._codec = codec

    def decode(
        self,
        payload: bytes,
        pts_us: int,
    ) -> list[av.VideoFrame]:
        """Decode one H.264 Annex B packet."""

        if self._codec is None:
            raise RuntimeError("Decoder is not configured")

        if not payload:
            return []

        if not self._has_annex_b_start_code(payload):
            raise ValueError(
                "Video packet must use Annex B format"
            )

        if pts_us < 0:
            raise ValueError("PTS cannot be negative")

        packet = av.Packet(payload)
        packet.pts = pts_us
        packet.dts = pts_us
        packet.time_base = Fraction(1, 1_000_000)

        try:
            return self._codec.decode(packet)
        except av.error.FFmpegError as error:
            raise ValueError(
                f"H.264 decoding failed: {error}"
            ) from error

    def flush(self) -> list[av.VideoFrame]:
        """Return delayed frames and release decoder."""

        if self._codec is None:
            return []

        try:
            return self._codec.decode(None)
        except av.error.FFmpegError as error:
            raise ValueError(
                f"H.264 decoder flush failed: {error}"
            ) from error
        finally:
            self._codec = None

    def reset(self) -> None:
        """Reset decoder."""

        self._codec = None

    @staticmethod
    def _has_annex_b_start_code(payload: bytes) -> bool:
        return any(
            payload.startswith(start_code)
            for start_code in ANNEX_B_START_CODES
        )

    @staticmethod
    def _extract_nal_units(payload: bytes) -> list[bytes]:
        """Extract NAL units using three- or four-byte start codes."""

        if not H264Decoder._has_annex_b_start_code(payload):
            raise ValueError(
                "Codec configuration must use Annex B format"
            )

        start_positions: list[tuple[int, int]] = []
        index = 0

        while index < len(payload):
            if payload.startswith(ANNEX_B_START_CODE, index):
                start_positions.append((index, 4))
                index += 4
            elif payload.startswith(ANNEX_B_START_CODE_3, index):
                start_positions.append((index, 3))
                index += 3
            else:
                index += 1

        nal_units = []

        for position, (start, code_length) in enumerate(start_positions):
            nal_start = start + code_length

            if position + 1 < len(start_positions):
                nal_end = start_positions[position + 1][0]
            else:
                nal_end = len(payload)

            nal_unit = payload[nal_start:nal_end]

            if nal_unit:
                nal_units.append(nal_unit)

        if not nal_units:
            raise ValueError("No NAL units found")

        return nal_units
