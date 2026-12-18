"""TCP server for receiving QSP v1 packets."""

from __future__ import annotations

import socket
import threading
from collections.abc import Callable

from qsor_stream_server.protocol.qsp import Packet, read_packet


class TCPReceiver:
    """Accept TCP connections and receive QSP packets."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8765,
        on_packet: Callable[[Packet], None] | None = None,
        on_client_connected: Callable[[tuple[str, int]], None] | None = None,
        on_client_disconnected: Callable[[], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port

        self.on_packet = on_packet
        self.on_client_connected = on_client_connected
        self.on_client_disconnected = on_client_disconnected
        self.on_error = on_error

        self._server_socket: socket.socket | None = None
        self._client_socket: socket.socket | None = None
        self._thread: threading.Thread | None = None

        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return (
            self._thread is not None
            and self._thread.is_alive()
        )

    def start(self) -> None:
        """Start the TCP receiver in a background thread."""

        with self._lock:
            if self.is_running:
                raise RuntimeError("TCP receiver is already running")

            self._stop_event.clear()

            server = socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM,
            )
            server.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_REUSEADDR,
                1,
            )

            try:
                server.bind((self.host, self.port))
                server.listen(1)
                server.settimeout(0.5)
            except OSError:
                server.close()
                raise

            self._server_socket = server

            self._thread = threading.Thread(
                target=self._accept_loop,
                name="QsorTCPReceiver",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        """Stop the receiver and close active connections."""

        self._stop_event.set()

        with self._lock:
            client = self._client_socket
            server = self._server_socket

            self._client_socket = None
            self._server_socket = None

        for connection in (client, server):
            if connection is not None:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

                try:
                    connection.close()
                except OSError:
                    pass

        thread = self._thread

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

        self._thread = None

    def _accept_loop(self) -> None:
        """Accept incoming client connections."""

        server = self._server_socket

        if server is None:
            return

        while not self._stop_event.is_set():
            try:
                client, address = server.accept()
            except socket.timeout:
                continue
            except OSError as error:
                if not self._stop_event.is_set():
                    self._report_error(error)
                break

            with self._lock:
                if self._stop_event.is_set():
                    client.close()
                    break

                self._client_socket = client

            try:
                if self.on_client_connected is not None:
                    self.on_client_connected(address)

                self._receive_loop(client)

            except Exception as error:
                if not self._stop_event.is_set():
                    self._report_error(error)

            finally:
                with self._lock:
                    if self._client_socket is client:
                        self._client_socket = None

                try:
                    client.close()
                except OSError:
                    pass

                if self.on_client_disconnected is not None:
                    self.on_client_disconnected()

    def _receive_loop(self, client: socket.socket) -> None:
        """Read QSP packets until the client disconnects."""

        while not self._stop_event.is_set():
            packet = read_packet(client)

            if packet is None:
                break

            if self.on_packet is not None:
                self.on_packet(packet)

    def _report_error(self, error: Exception) -> None:
        if self.on_error is not None:
            self.on_error(error)