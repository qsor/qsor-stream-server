
"""TCP video stream server combining QSP reception and H.264 decoding."""

from __future__ import annotations

from collections.abc import Callable

import av

from qsor_stream_server.network.tcp_server import TCPReceiver
from qsor_stream_server.protocol.qsp import Packet
from qsor_stream_server.video.stream_processor import VideoStreamProcessor


FrameCallback = Callable[[av.VideoFrame], None]
ClientCallback = Callable[[tuple[str, int]], None]
DisconnectCallback = Callable[[], None]
ErrorCallback = Callable[[Exception], None]


class VideoStreamServer:
    """Receive QSP packets and publish decoded H.264 frames."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8765,
        on_frame: FrameCallback | None = None,
        on_client_connected: ClientCallback | None = None,
        on_client_disconnected: DisconnectCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None:
        self.on_frame = on_frame
        self.on_client_connected = on_client_connected
        self.on_client_disconnected = on_client_disconnected
        self.on_error = on_error

        self.processor = VideoStreamProcessor(
            on_frame=self._handle_frame,
        )

        self.receiver = TCPReceiver(
            host=host,
            port=port,
            on_packet=self._handle_packet,
            on_client_connected=self._handle_client_connected,
            on_client_disconnected=self._handle_client_disconnected,
            on_error=self._handle_error,
        )

    @property
    def is_running(self) -> bool:
        return self.receiver.is_running

    @property
    def is_configured(self) -> bool:
        return self.processor.is_configured

    @property
    def frames_decoded(self) -> int:
        return self.processor.frames_decoded

    def start(self) -> None:
        """Start accepting TCP connections."""

        self.receiver.start()

    def stop(self) -> None:
        """Stop the server and reset the decoder."""

        self.receiver.stop()
        self.processor.reset()

    def _handle_packet(self, packet: Packet) -> None:
        try:
            self.processor.process(packet)
        except Exception as error:
            self._handle_error(error)
            raise

    def _handle_frame(self, frame: av.VideoFrame) -> None:
        if self.on_frame is not None:
            self.on_frame(frame)

    def _handle_client_connected(
        self,
        address: tuple[str, int],
    ) -> None:
        self.processor.reset()

        if self.on_client_connected is not None:
            self.on_client_connected(address)

    def _handle_client_disconnected(self) -> None:
        self.processor.reset()

        if self.on_client_disconnected is not None:
            self.on_client_disconnected()

    def _handle_error(self, error: Exception) -> None:
        if self.on_error is not None:
            self.on_error(error)
