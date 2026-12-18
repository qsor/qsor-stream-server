# Qsor Stream Server

Desktop application for receiving an Android screen stream over USB and displaying it in real time.

**Current version: 0.0.2 (early development)**

The PC application is built with Python and PySide6. The Android companion is maintained separately in [qsor-stream-android](https://github.com/qsor/qsor-stream-android).

## Features

- Android device discovery through ADB.
- Device connection-state monitoring.
- Automatic ADB USB port forwarding (`adb reverse`).
- Android screen capture using MediaProjection.
- Hardware H.264 video encoding on Android.
- QSP v1 streaming protocol.
- TCP video transport over USB.
- H.264 video decoding using PyAV.
- Real-time desktop video preview.
- Automatic handling of client disconnection.
- Background ADB discovery and forwarding setup.
- Linux desktop support.

## Architecture

```text
Android Device
     |
     | MediaProjection
     v
Screen Capture
     |
     | MediaCodec
     v
H.264 Encoder
     |
     | QSP v1 / TCP
     | ADB Reverse
     v
PC / Linux
     |
     | TCP Receiver
     v
QSP Packet Parser
     |
     | H.264
     v
PyAV Decoder
     |
     v
PySide6 Video Preview
```

## Requirements

- Python 3.10 or newer
- ADB (Android Debug Bridge)
- Android device with USB debugging enabled
- USB cable supporting data transfer
- Android companion application

## Installation

### Kali Linux

Install system packages:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip adb
```

Clone the repository:

```bash
git clone https://github.com/qsor/qsor-stream-server.git
cd qsor-stream-server
```

For the 0.0.2 development branch:

```bash
git switch feature/v0.0.2-linux
```

Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the application:

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Android connection

1. Enable Developer options and USB debugging on Android.
2. Connect the phone to the PC using a USB data cable.
3. Accept the USB debugging authorization prompt.
4. Verify that ADB detects the device:

```bash
adb devices
```

5. Wait for the device to appear in the desktop application's device list.

**USB port forwarding is configured automatically.**

When the application detects an authorized Android device, it executes the equivalent of:

```bash
adb reverse tcp:8765 tcp:8765
```

No manual forwarding command is required.

The application performs this setup in the background and reports the result in its logs.

## Run

Start the desktop application:

```bash
python -m qsor_stream_server
```

Or use the installed command:

```bash
qsor-stream-server
```

In the desktop application:

1. Wait for the Android device to appear.
2. Press **Start stream**.
3. Open the Android companion application.
4. Start screen capture and grant MediaProjection permission.
5. The live video preview should appear on the PC.

The PC receiver listens on TCP port `8765`.

**Important:** Only one instance of the PC application should use port `8765` at a time.

## QSP v1 protocol

QSP is the transport protocol used to send encoded video from Android to the PC.

The packet header is 20 bytes and uses Big Endian byte order.

| Field | Size |
|---|---:|
| Magic | 4 bytes |
| Version | 1 byte |
| Packet type | 1 byte |
| Flags | 2 bytes |
| Payload length | 4 bytes |
| Presentation timestamp | 8 bytes |

Packet types:

- `0x01` — CODEC_CONFIG
- `0x02` — VIDEO_FRAME
- `0x03` — STREAM_END

Protocol documentation: [docs/QSP_V1.md](docs/QSP_V1.md).

## Development

Activate the virtual environment:

```bash
source .venv/bin/activate
```

Run the test suite:

```bash
python -m pytest -v
```

## Current limitations

- No audio streaming yet.
- No virtual camera output.
- No direct OBS integration.
- USB transport currently uses ADB reverse.
- Wi-Fi streaming is not implemented.
- Windows desktop support is not yet validated.

## Roadmap

- **0.0.1:** desktop foundation and ADB device discovery.
- **0.0.2:** Android screen capture, H.264 encoding, USB streaming, automatic ADB forwarding and live PC preview.
- **0.0.3:** OBS video output and initial audio support.
- **0.0.4:** performance, latency and connection improvements.
- **0.0.5:** settings, diagnostics and stabilization.

## License

MIT. See [LICENSE](LICENSE).
