# Qsor Stream Server

Desktop application for receiving an Android screen stream and making it available to OBS.

**Current version: 0.0.1 (early development)**

This repository contains the PC application. The Android companion is maintained separately in [qsor-stream-android](https://github.com/qsor/qsor-stream-android).

## 0.0.1 scope

- Cross-platform Python application structure (Linux first, Windows planned).
- PySide6 desktop interface.
- Android device discovery through ADB.
- Device connection-state display (`Connected`, `Unauthorized`, `Offline`, and USB permission errors).
- Background ADB discovery so periodic scans do not block the interface.
- Short disconnect confirmation window to ignore a single empty ADB scan.
- One-shot screenshot capture through ADB as an initial transport/preview test.
- Basic application logging.

This version does **not** provide continuous video, audio capture, a virtual camera, or an OBS source yet. Those will be introduced incrementally in later versions.

## Requirements

- Python 3.10 or newer
- ADB (Android Debug Bridge)
- USB debugging enabled on the Android device
- A USB cable that supports data

### Kali Linux setup

Install system packages:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip adb
```

Clone and enter the repository:

```bash
git clone https://github.com/qsor/qsor-stream-server.git
cd qsor-stream-server
git switch feature/v0.0.1-linux
```

Create a virtual environment and install the application:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If your system blocks access to the phone over USB, check the device's USB mode and Linux USB permissions. Do not run the desktop application as root as a routine workaround.

## Run

```bash
python -m qsor_stream_server
```

Or, after installation:

```bash
qsor-stream-server
```

## Connect an Android device

1. Enable Developer options and USB debugging on the phone.
2. Connect it to the computer with a data-capable USB cable.
3. Accept the debugging authorization prompt on the phone.
4. Open Qsor Stream Server and press **Refresh devices**.
5. Select the device and press **Capture screenshot**.

The preview is a single screenshot used to verify ADB communication. It is not a live stream.

## Development

Run tests:

```bash
pytest
```

## Roadmap

- **0.0.1:** desktop foundation, ADB discovery, device status, screenshot preview.
- **0.0.2:** Android screen capture and continuous video preview.
- **0.0.3:** initial OBS video/audio output.
- **0.0.4:** encoding, latency, reconnect, and Wi-Fi improvements.
- **0.0.5:** settings, diagnostics, stabilization, and Linux alpha release.

## License

MIT. See [LICENSE](LICENSE).
