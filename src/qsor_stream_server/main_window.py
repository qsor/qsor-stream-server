"""Main PySide6 window."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .adb import AdbClient, AdbError, AndroidDevice

logger = logging.getLogger(__name__)
EMPTY_SCAN_GRACE_COUNT = 2


class AdbScanWorker(QThread):
    """Run ADB discovery outside the GUI thread."""

    completed = Signal(object, object)

    def __init__(self, adb: AdbClient, parent=None) -> None:
        super().__init__(parent)
        self.adb = adb

    def run(self) -> None:
        try:
            self.completed.emit(self.adb.list_devices(), None)
        except AdbError as exc:
            self.completed.emit(None, str(exc))


class MainWindow(QMainWindow):
    def __init__(self, adb: AdbClient | None = None) -> None:
        super().__init__()
        self.adb = adb or AdbClient()
        self.devices: list[AndroidDevice] = []
        self._screenshot_pixmap = QPixmap()
        self._scan_worker: AdbScanWorker | None = None
        self._empty_scan_count = 0

        self.setWindowTitle("Qsor Stream Server")
        self.resize(1040, 680)
        self.setMinimumSize(760, 520)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(18)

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
        self.version_label = QLabel("VERSION 0.0.1")
        self.version_label.setObjectName("version")
        header.addWidget(self.version_label, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.status_label = QLabel("ADB status: checking…")
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)

        device_row = QHBoxLayout()
        self.device_combo = QComboBox()
        self.device_combo.setMinimumHeight(42)
        self.device_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.device_combo.currentIndexChanged.connect(self._update_selection)
        self.refresh_button = QPushButton("Refresh devices")
        self.refresh_button.setMinimumHeight(42)
        self.refresh_button.clicked.connect(self.refresh_devices)
        device_row.addWidget(self.device_combo, 1)
        device_row.addWidget(self.refresh_button)
        layout.addLayout(device_row)

        preview_frame = QFrame()
        preview_frame.setObjectName("previewFrame")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(14, 14, 14, 14)
        preview_title = QLabel("SCREEN PREVIEW")
        preview_title.setObjectName("sectionTitle")
        preview_layout.addWidget(preview_title)

        self.preview = QLabel("Connect an Android device, then capture a screenshot.")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(300)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview.setScaledContents(False)
        preview_layout.addWidget(self.preview, 1)
        layout.addWidget(preview_frame, 1)

        footer = QHBoxLayout()
        self.device_state = QLabel("No device selected")
        self.device_state.setObjectName("muted")
        footer.addWidget(self.device_state)
        footer.addStretch()
        self.capture_button = QPushButton("Capture screenshot")
        self.capture_button.setObjectName("primary")
        self.capture_button.setMinimumHeight(42)
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(self.capture_screenshot)
        footer.addWidget(self.capture_button)
        layout.addLayout(footer)

        self.setStyleSheet("""
            QWidget#root { background: #101318; color: #e8edf5; }
            QLabel#brand { color: #f3f6fb; font-size: 24px; font-weight: 800; letter-spacing: 3px; }
            QLabel#subtitle, QLabel#version, QLabel#sectionTitle {
                color: #8492a6; font-size: 10px; font-weight: 700; letter-spacing: 2px;
            }
            QLabel#status { background: #191f28; border: 1px solid #293342;
                border-radius: 8px; padding: 12px 14px; color: #a9bacd; }
            QComboBox, QPushButton { background: #1b222d; color: #e8edf5;
                border: 1px solid #303b4b; border-radius: 8px; padding: 8px 13px; }
            QComboBox:focus, QPushButton:focus { border: 1px solid #6b9cff; }
            QPushButton:hover { background: #263243; }
            QPushButton:disabled { color: #667386; background: #171c24; }
            QPushButton#primary { background: #477df5; border: 0; color: white; font-weight: 700; }
            QPushButton#primary:hover { background: #5b8cff; }
            QFrame#previewFrame { background: #151a22; border: 1px solid #293342; border-radius: 12px; }
            QLabel#preview { background: #0c0f14; border: 1px dashed #303b4b;
                border-radius: 8px; color: #718096; padding: 12px; }
            QLabel#muted { color: #8492a6; }
        """)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_devices)
        self.refresh_timer.start(5000)
        self.refresh_devices()

    def refresh_devices(self) -> None:
        """Start a non-blocking ADB scan if one is not already running."""
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return

        self.refresh_button.setEnabled(False)
        self.status_label.setText("ADB status: scanning…")
        worker = AdbScanWorker(self.adb, self)
        worker.completed.connect(self._on_scan_completed)
        worker.finished.connect(self._on_scan_finished)
        self._scan_worker = worker
        worker.start()

    def _on_scan_completed(self, devices, error) -> None:
        if error is not None:
            if not self.adb.available:
                self.status_label.setText("ADB status: unavailable — install Android platform tools")
            else:
                self.status_label.setText(f"ADB status: error — {error}")
            logger.warning("ADB device scan failed: %s", error)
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

        previous = self.device_combo.currentData()
        self.devices = scanned_devices
        self.device_combo.clear()

        for device in self.devices:
            self.device_combo.addItem(
                f"{device.serial}  ·  {device.display_status}", device.serial
            )

        if previous:
            index = self.device_combo.findData(previous)
            if index >= 0:
                self.device_combo.setCurrentIndex(index)

        self._update_selection()
        self._update_adb_status()
        logger.info("ADB device scan completed: %d device(s)", len(self.devices))

    def _on_scan_finished(self) -> None:
        self.refresh_button.setEnabled(True)
        self._scan_worker = None

    def _update_adb_status(self) -> None:
        if not self.adb.available:
            self.status_label.setText("ADB status: unavailable")
        elif any(device.is_ready for device in self.devices):
            self.status_label.setText("ADB status: device connected")
        elif any(device.state == "unauthorized" for device in self.devices):
            self.status_label.setText(
                "ADB status: authorization required — check your phone"
            )
        elif any(device.state == "offline" for device in self.devices):
            self.status_label.setText("ADB status: device offline")
        elif self.devices:
            self.status_label.setText("ADB status: device detected")
        else:
            self.status_label.setText("ADB status: waiting for device")

    def _update_selection(self) -> None:
        serial = self.device_combo.currentData()
        device = next((item for item in self.devices if item.serial == serial), None)
        ready = bool(device and device.is_ready)
        self.capture_button.setEnabled(ready)
        if device:
            self.device_state.setText(device.display_status)
        else:
            self.device_state.setText("No Android device detected")

    def capture_screenshot(self) -> None:
        serial = self.device_combo.currentData()
        if not serial:
            return
        self.capture_button.setEnabled(False)
        self.device_state.setText("Capturing screenshot…")
        try:
            png_data = self.adb.capture_screenshot(serial)
            pixmap = QPixmap()
            if not pixmap.loadFromData(png_data, "PNG"):
                raise AdbError("Could not decode the screenshot image.")
            self._screenshot_pixmap = pixmap
            self._update_preview()
            self.device_state.setText(f"Screenshot received · {pixmap.width()}×{pixmap.height()}")
            logger.info("Screenshot captured from %s", serial)
        except AdbError as exc:
            self.device_state.setText("Screenshot capture failed")
            logger.exception("Screenshot capture failed")
            QMessageBox.warning(self, "Capture failed", str(exc))
        finally:
            self._update_selection()

    def _update_preview(self) -> None:
        if not self._screenshot_pixmap.isNull():
            self.preview.setPixmap(
                self._screenshot_pixmap.scaled(
                    self.preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self._update_preview()
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self.refresh_timer.stop()
        if self._scan_worker is not None and self._scan_worker.isRunning():
            # ADB discovery has a 10-second subprocess timeout.
            self._scan_worker.wait(11000)
        super().closeEvent(event)
