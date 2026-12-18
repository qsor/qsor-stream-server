"""Small, platform-independent ADB client used by the desktop application."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


class AdbError(RuntimeError):
    """Raised when ADB is missing or a command fails."""


@dataclass(frozen=True)
class AndroidDevice:
    """An Android device reported by `adb devices -l`."""

    serial: str
    state: str
    details: str = ""

    @property
    def is_ready(self) -> bool:
        return self.state == "device"

    @property
    def display_status(self) -> str:
        """Return a user-facing connection status for the ADB state."""
        statuses = {
            "device": "Connected",
            "unauthorized": "Unauthorized — allow USB debugging on phone",
            "offline": "Offline",
            "no permissions": "USB permission denied",
        }
        return statuses.get(self.state, self.state.replace("_", " ").capitalize())


def parse_devices(output: str) -> list[AndroidDevice]:
    """Parse the output of `adb devices -l`."""
    devices: list[AndroidDevice] = []

    for raw_line in output.splitlines():
        line = raw_line.strip()

        if not line or line.startswith("List of devices attached"):
            continue

        parts = line.split()

        if len(parts) < 2:
            continue

        state = parts[1]
        detail_parts = parts[2:]

        if state == "no" and detail_parts and detail_parts[0] == "permissions":
            state = "no permissions"
            detail_parts = detail_parts[1:]

        devices.append(
            AndroidDevice(
                serial=parts[0],
                state=state,
                details=" ".join(detail_parts),
            )
        )

    return devices


class AdbClient:
    """ADB wrapper. No shell is used, so arguments are passed safely."""

    def __init__(self, executable: str | None = None) -> None:
        self.executable = executable or shutil.which("adb")

    @property
    def available(self) -> bool:
        return bool(self.executable)

    def _run(self, *args: str, timeout: int = 10) -> bytes:
        if not self.executable:
            raise AdbError(
                "ADB was not found. Install Android platform tools and ensure "
                "the 'adb' command is available in PATH."
            )

        try:
            result = subprocess.run(
                [self.executable, *args],
                check=False,
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdbError("ADB command timed out.") from exc
        except OSError as exc:
            raise AdbError(f"Could not start ADB: {exc}") from exc

        if result.returncode != 0:
            message = result.stderr.decode(
                "utf-8",
                errors="replace",
            ).strip()

            raise AdbError(message or "ADB command failed.")

        return result.stdout

    def list_devices(self) -> list[AndroidDevice]:
        """Return connected Android devices."""
        output = self._run(
            "devices",
            "-l",
        ).decode("utf-8", errors="replace")

        return parse_devices(output)

    def reverse_port(
        self,
        serial: str,
        remote_port: int = 8765,
        local_port: int = 8765,
    ) -> None:
        """Forward a device TCP port to the local computer using ADB reverse."""

        if not serial:
            raise AdbError("Android device serial is required.")

        if not 1 <= remote_port <= 65535:
            raise AdbError("Invalid remote TCP port.")

        if not 1 <= local_port <= 65535:
            raise AdbError("Invalid local TCP port.")

        self._run(
            "-s",
            serial,
            "reverse",
            f"tcp:{remote_port}",
            f"tcp:{local_port}",
        )

    def capture_screenshot(self, serial: str) -> bytes:
        """Return a PNG screenshot from the selected device."""

        if not serial:
            raise AdbError("Select an Android device first.")

        data = self._run(
            "-s",
            serial,
            "exec-out",
            "screencap",
            "-p",
            timeout=20,
        )

        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AdbError("The device did not return a valid PNG screenshot.")

        return data