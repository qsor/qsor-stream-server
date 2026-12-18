"""Main PySide6 window."""

from __future__ import annotations

import logging

import numpy as np

from PySide6.QtCore import Qt, QThread, QTimer, Signal, QObject
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .adb import AdbClient, AdbError, AndroidDevice
from .video.stream_server import VideoStreamServer

logger = logging.getLogger(__name__)

EMPTY_SCAN_GRACE_COUNT = 2
STREAM_PORT = 8765


class AdbScanWorker(QThread):
    """Run ADB discovery and port forwarding outside the GUI thread."""

    completed = Signal(object, object, object)

    def __init__(
        self,
        adb: AdbClient,
        configured_serials: set[str],
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.adb = adb
        self.configured_serials = set(configured_serials)

    def run(self) -> None:
        try:
            devices = self.adb.list_devices()
        except AdbError as exc:
            self.completed.emit(None, str(exc), {})
            return

        reverse_results: dict[str, str | None] = {}

        for device in devices:
            if not device.is_ready:
                continue

            if device.serial in self.configured_serials:
                continue

            try:
                self.adb.reverse_port(
                    device.serial,
                    remote_port=STREAM_PORT,
                    local_port=STREAM_PORT,
                )

                reverse_results[device.serial] = None

                logger.info(
                    "ADB reverse configured for device %s: tcp:%d -> tcp:%d",
                    device.serial,
                    STREAM_PORT,
                    STREAM_PORT,
                )

            except AdbError as exc:
                reverse_results[device.serial] = str(exc)

                logger.warning(
                    "Could not configure ADB reverse for %s: %s",
                    device.serial,
                    exc,
                )

        self.completed.emit(devices, None, reverse_results)


class StreamSignals(QObject):
    """Deliver stream events safely to the GUI thread."""

    frame_ready = Signal(object)
    client_connected = Signal(object)
    client_disconnected = Signal()
    error_occurred = Signal(str)


class MainWindow(QMainWindow):
    def __init__(self, adb: AdbClient | None = None) -> None:
        super().__init__()

        self.adb = adb or AdbClient()
        self.devices: list[AndroidDevice] = []

        self._scan_worker: AdbScanWorker | None = None
        self._empty_scan_count = 0

        # Devices for which ADB reverse has already been configured.
        self._reverse_configured_serials: set[str] = set()

        self._reverse_errors: dict[str, str] = {}

        self._stream_signals = StreamSignals(self)

        self._stream_signals.frame_ready.connect(
            self._display_frame
        )
        self._stream_signals.client_connected.connect(
            self._on_stream_client_connected
        )
        self._stream_signals.client_disconnected.connect(
            self._on_stream_client_disconnected
        )
        self._stream_signals.error_occurred.connect(
            self._on_stream_error
        )

        self.stream_server = VideoStreamServer(
            host="0.0.0.0",
            port=STREAM_PORT,
            on_frame=self._handle_video_frame,
            on_client_connected=self._handle_client_connected,
            on_client_disconnected=self._handle_client_disconnected,
            on_error=self._handle_stream_error,
        )

        self.setWindowTitle("Qsor Stream Server")
        self.resize(1040, 680)
        self.setMinimumSize(760, 520)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(18)

        # Header
        header = QHBoxLayout()
        brand = QVBoxLayout()

        title = QLabel("QSOR STREAM")
        title.setObjectName("brand")

        subtitle = QLabel("ANDROID  /  DESKTOP BRIDGE")
        subtitle.setObjectName("subtitle")

        brand.addWidget(title)
        brand.addWidget(subtitle)

        header.addLayout(brand)
        header.addStretch()

        self.version_label = QLabel("VERSION 0.0.2")
        self.version_label.setObjectName("version")

        header.addWidget(
            self.version_label,
            alignment=Qt.AlignmentFlag.AlignTop,
        )

        layout.addLayout(header)

        # ADB status
        self.status_label = QLabel("ADB status: checking…")
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)

        # Device selection
        device_row = QHBoxLayout()

        self.device_combo = QComboBox()
        self.device_combo.setMinimumHeight(42)
        self.device_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.device_combo.currentIndexChanged.connect(
            self._update_selection
        )

        self.refresh_button = QPushButton("Refresh devices")
        self.refresh_button.setMinimumHeight(42)
        self.refresh_button.clicked.connect(
            self.refresh_devices
        )

        device_row.addWidget(self.device_combo, 1)
        device_row.addWidget(self.refresh_button)

        layout.addLayout(device_row)

        # Video preview
        preview_frame = QFrame()
        preview_frame.setObjectName("previewFrame")

        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(14, 14, 14, 14)

        preview_title = QLabel("SCREEN PREVIEW")
        preview_title.setObjectName("sectionTitle")
        preview_layout.addWidget(preview_title)

        self.preview = QLabel(
            "Start the stream and connect your Android device."
        )
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(300)
        self.preview.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.preview.setScaledContents(False)

        preview_layout.addWidget(self.preview, 1)
        layout.addWidget(preview_frame, 1)

        # Footer
        footer = QHBoxLayout()

        self.device_state = QLabel("No device selected")
        self.device_state.setObjectName("muted")
        footer.addWidget(self.device_state)

        footer.addStretch()

        self.stream_status = QLabel("Stream stopped")
        self.stream_status.setObjectName("muted")
        footer.addWidget(self.stream_status)

        self.start_stream_button = QPushButton("Start stream")
        self.start_stream_button.setObjectName("primary")
        self.start_stream_button.setMinimumHeight(42)
        self.start_stream_button.clicked.connect(
            self.start_stream
        )
        footer.addWidget(self.start_stream_button)

        self.stop_stream_button = QPushButton("Stop stream")
        self.stop_stream_button.setMinimumHeight(42)
        self.stop_stream_button.setEnabled(False)
        self.stop_stream_button.clicked.connect(
            self.stop_stream
        )
        footer.addWidget(self.stop_stream_button)

        layout.addLayout(footer)

        # Styling
        self.setStyleSheet("""
            QWidget#root {
                background: #101318;
                color: #e8edf5;
            }

            QLabel#brand {
                color: #f3f6fb;
                font-size: 24px;
                font-weight: 800;
                letter-spacing: 3px;
            }

            QLabel#subtitle,
            QLabel#version,
            QLabel#sectionTitle {
                color: #8492a6;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 2px;
            }

            QLabel#status {
                background: #191f28;
                border: 1px solid #293342;
                border-radius: 8px;
                padding: 12px 14px;
                color: #a9bacd;
            }

            QComboBox,
            QPushButton {
                background: #1b222d;
                color: #e8edf5;
                border: 1px solid #303b4b;
                border-radius: 8px;
                padding: 8px 13px;
            }

            QComboBox:focus,
            QPushButton:focus {
                border: 1px solid #6b9cff;
            }

            QPushButton:hover {
                background: #263243;
            }

            QPushButton:disabled {
                color: #667386;
                background: #171c24;
            }

            QPushButton#primary {
                background: #477df5;
                border: 0;
                color: white;
                font-weight: 700;
            }

            QPushButton#primary:hover {
                background: #5b8cff;
            }

            QFrame#previewFrame {
                background: #151a22;
                border: 1px solid #293342;
                border-radius: 12px;
            }

            QLabel#preview {
                background: #0c0f14;
                border: 1px dashed #303b4b;
                border-radius: 8px;
                color: #718096;
                padding: 12px;
            }

            QLabel#muted {
                color: #8492a6;
            }
        """)

        # Periodic ADB discovery
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(
            self.refresh_devices
        )
        self.refresh_timer.start(5000)

        self.refresh_devices()

    # ------------------------------------------------------------------
    # ADB
    # ------------------------------------------------------------------

    def refresh_devices(self) -> None:
        """Start a non-blocking ADB scan if one is not already running."""

        if (
            self._scan_worker is not None
            and self._scan_worker.isRunning()
        ):
            return

        self.refresh_button.setEnabled(False)
        self.status_label.setText("ADB status: scanning…")

        worker = AdbScanWorker(
            self.adb,
            self._reverse_configured_serials,
            self,
        )

        worker.completed.connect(
            self._on_scan_completed
        )
        worker.finished.connect(
            self._on_scan_finished
        )

        self._scan_worker = worker
        worker.start()

    def _on_scan_completed(
        self,
        devices,
        error,
        reverse_results,
    ) -> None:
        if error is not None:
            if not self.adb.available:
                self.status_label.setText(
                    "ADB status: unavailable — install Android platform tools"
                )
            else:
                self.status_label.setText(
                    f"ADB status: error — {error}"
                )

            logger.warning(
                "ADB device scan failed: %s",
                error,
            )
            return

        scanned_devices: list[AndroidDevice] = devices

        if not scanned_devices and self.devices:
            self._empty_scan_count += 1

            if self._empty_scan_count < EMPTY_SCAN_GRACE_COUNT:
                self.status_label.setText(
                    "ADB status: no response — confirming device disconnect…"
                )

                logger.warning(
                    "ADB returned no devices; retaining previous list "
                    "(confirmation %d/%d)",
                    self._empty_scan_count,
                    EMPTY_SCAN_GRACE_COUNT,
                )
                return
        else:
            self._empty_scan_count = 0

        # Keep only devices that are still connected and ready.
        ready_serials = {
            device.serial
            for device in scanned_devices
            if device.is_ready
        }

        self._reverse_configured_serials.intersection_update(
            ready_serials
        )

        # Store reverse setup results.
        for serial, reverse_error in reverse_results.items():
            if reverse_error is None:
                self._reverse_configured_serials.add(serial)
                self._reverse_errors.pop(serial, None)
            else:
                self._reverse_errors[serial] = reverse_error

        previous = self.device_combo.currentData()

        self.devices = scanned_devices
        self.device_combo.clear()

        for device in self.devices:
            self.device_combo.addItem(
                f"{device.serial}  ·  {device.display_status}",
                device.serial,
            )

        if previous:
            index = self.device_combo.findData(previous)

            if index >= 0:
                self.device_combo.setCurrentIndex(index)

        self._update_selection()
        self._update_adb_status()

        logger.info(
            "ADB device scan completed: %d device(s)",
            len(self.devices),
        )

    def _on_scan_finished(self) -> None:
        self.refresh_button.setEnabled(True)
        self._scan_worker = None

    def _update_adb_status(self) -> None:
        if not self.adb.available:
            self.status_label.setText(
                "ADB status: unavailable"
            )
            return

        ready_devices = [
            device
            for device in self.devices
            if device.is_ready
        ]

        reverse_errors = [
            (serial, error)
            for serial, error in self._reverse_errors.items()
            if any(
                device.serial == serial and device.is_ready
                for device in self.devices
            )
        ]

        if reverse_errors:
            serial, error = reverse_errors[0]

            self.status_label.setText(
                f"ADB reverse failed for {serial}: {error}"
            )
            return

        if ready_devices:
            self.status_label.setText(
                "ADB status: device connected · USB forwarding ready"
            )
        elif any(
            device.state == "unauthorized"
            for device in self.devices
        ):
            self.status_label.setText(
                "ADB status: authorization required — check your phone"
            )
        elif any(
            device.state == "offline"
            for device in self.devices
        ):
            self.status_label.setText(
                "ADB status: device offline"
            )
        elif self.devices:
            self.status_label.setText(
                "ADB status: device detected"
            )
        else:
            self.status_label.setText(
                "ADB status: waiting for device"
            )

    def _update_selection(self) -> None:
        serial = self.device_combo.currentData()

        device = next(
            (
                item
                for item in self.devices
                if item.serial == serial
            ),
            None,
        )

        if device:
            self.device_state.setText(
                device.display_status
            )
        else:
            self.device_state.setText(
                "No device selected"
            )

    # ------------------------------------------------------------------
    # Video stream
    # ------------------------------------------------------------------

    def start_stream(self) -> None:
        """Start the TCP video receiver."""

        try:
            self.stream_server.start()
        except Exception as exc:
            logger.exception(
                "Could not start video stream server"
            )

            self.stream_status.setText(
                "Stream failed to start"
            )
            self.preview.setText(
                f"Could not start stream:\n{exc}"
            )
            return

        self.start_stream_button.setEnabled(False)
        self.stop_stream_button.setEnabled(True)

        self.stream_status.setText(
            "Waiting for Android…"
        )
        self.preview.setText(
            "Waiting for Android connection…\n"
            f"TCP port: {STREAM_PORT}"
        )

        logger.info(
            "Video stream server started on port %d",
            STREAM_PORT,
        )

    def stop_stream(self) -> None:
        """Stop the TCP video receiver."""

        self.stream_server.stop()

        self.start_stream_button.setEnabled(True)
        self.stop_stream_button.setEnabled(False)

        self.stream_status.setText(
            "Stream stopped"
        )
        self.preview.setPixmap(QPixmap())
        self.preview.setText(
            "Stream stopped"
        )

        logger.info(
            "Video stream server stopped"
        )

    def _handle_video_frame(self, frame) -> None:
        """Convert a decoded frame and forward it to the GUI thread."""

        try:
            rgb_frame = frame.to_ndarray(
                format="rgb24"
            )
            rgb_frame = np.ascontiguousarray(
                rgb_frame
            )

            height, width, _ = rgb_frame.shape
            bytes_per_line = rgb_frame.strides[0]

            image = QImage(
                rgb_frame.data,
                width,
                height,
                bytes_per_line,
                QImage.Format.Format_RGB888,
            ).copy()

            self._stream_signals.frame_ready.emit(
                image
            )

        except Exception as exc:
            logger.exception(
                "Could not convert decoded video frame"
            )

            self._stream_signals.error_occurred.emit(
                str(exc)
            )

    def _display_frame(self, image: QImage) -> None:
        """Display a video frame in the preview widget."""

        if image.isNull():
            return

        pixmap = QPixmap.fromImage(image)

        self.preview.setPixmap(
            pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

        self.stream_status.setText(
            f"Live · {image.width()}×{image.height()}"
        )

    def _handle_client_connected(self, address) -> None:
        self._stream_signals.client_connected.emit(
            address
        )

    def _on_stream_client_connected(self, address) -> None:
        self.stream_status.setText(
            "Android connected"
        )
        self.preview.setText(
            "Receiving video…"
        )

        logger.info(
            "Android stream client connected: %s",
            address,
        )

    def _handle_client_disconnected(self) -> None:
        self._stream_signals.client_disconnected.emit()

    def _on_stream_client_disconnected(self) -> None:
        self.stream_status.setText(
            "Android disconnected"
        )
        self.preview.setPixmap(QPixmap())
        self.preview.setText(
            "Android disconnected.\nWaiting for reconnection…"
        )

        logger.info(
            "Android stream client disconnected"
        )

    def _handle_stream_error(self, error: Exception) -> None:
        self._stream_signals.error_occurred.emit(
            str(error)
        )

    def _on_stream_error(self, error: str) -> None:
        self.stream_status.setText(
            "Stream error"
        )

        logger.error(
            "Video stream error: %s",
            error,
        )

    # ------------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------------

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        pixmap = self.preview.pixmap()

        if pixmap is not None and not pixmap.isNull():
            self.preview.setPixmap(
                pixmap.scaled(
                    self.preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        super().resizeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self.refresh_timer.stop()

        if (
            self._scan_worker is not None
            and self._scan_worker.isRunning()
        ):
            self._scan_worker.wait(11000)

        self.stream_server.stop()

        super().closeEvent(event)