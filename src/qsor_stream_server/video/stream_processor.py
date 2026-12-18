
"""QSP video stream processor."""

from __future__ import annotations

from collections.abc import Callable

import av

from qsor_stream_server.protocol.qsp import Packet, PacketType
from qsor_stream_server.video.h264_decoder import H264Decoder


FrameCallback = Callable[[av.VideoFrame], None]


class VideoStreamProcessor:
    """Process QSP packets and decode H.264 video frames."""

    def __init__(
        self,
        on_frame: FrameCallback | None = None,
    ) -> None:
        self._decoder = H264Decoder()
        self._on_frame = on_frame
        self._frames_decoded = 0

    @property
    def is_configured(self) -> bool:
        return self._decoder.is_configured

    @property
    def frames_decoded(self) -> int:
        return self._frames_decoded

    def process(self, packet: Packet) -> list[av.VideoFrame]:
        """Process one QSP packet and return decoded frames."""

        if packet.packet_type == PacketType.CODEC_CONFIG:
            self._decoder.configure(packet.payload)
            return []

        if packet.packet_type == PacketType.VIDEO_FRAME:
            if not self._decoder.is_configured:
                raise RuntimeError(
                    "Received video frame before codec configuration"
                )

            frames = self._decoder.decode(
                packet.payload,
                packet.pts_us,
            )

            self._publish_frames(frames)
            return frames

        if packet.packet_type == PacketType.STREAM_END:
            frames = self._decoder.flush()
            self._publish_frames(frames)
            return frames

        raise ValueError(
            f"Unsupported QSP packet type: {packet.packet_type}"
        )

    def reset(self) -> None:
        """Reset decoder and frame counter."""

        self._decoder.reset()
        self._frames_decoded = 0

    def _publish_frames(
        self,
        frames: list[av.VideoFrame],
    ) -> None:
        for frame in frames:
            self._frames_decoded += 1

            if self._on_frame is not None:
                self._on_frame(frame)
