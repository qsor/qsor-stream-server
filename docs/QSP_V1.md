# QSP v1 — H.264 Payload Format

## Transport

QSP v1 uses TCP.

All multi-byte header fields use Big Endian byte order.

Header size: 20 bytes.

| Field | Size |
|---|---:|
| Magic (`QSOR`) | 4 bytes |
| Version (`1`) | 1 byte |
| Packet type | 1 byte |
| Flags | 2 bytes |
| Payload length | 4 bytes |
| Presentation timestamp (microseconds) | 8 bytes |

## Packet types

### CODEC_CONFIG (0x01)

Contains H.264 codec configuration.

Payload consists of two NAL units in this order:

1. SPS (Sequence Parameter Set)
2. PPS (Picture Parameter Set)

Each NAL unit MUST use an Annex B start code, which may be three or four bytes long:

- Three-byte start code: `00 00 01`
- Four-byte start code: `00 00 00 01`

Example layout:

```text
00 00 00 01 [SPS]
00 00 00 01 [PPS]
```

Flags: NONE.

PTS: 0.

### VIDEO_FRAME (0x02)

Contains one encoded H.264 output buffer.

The payload MUST use Annex B format.

Every NAL unit MUST be prefixed with an Annex B start code, which may be three or four bytes long.

PTS contains the original MediaCodec `presentationTimeUs` value.

KEYFRAME flag (`0x0001`) is set when the encoded output buffer represents a keyframe.

### STREAM_END (0x03)

Signals the end of the video stream.

Payload length: 0.

Flags: NONE.

PTS: 0.

## Android sender requirements

1. Obtain SPS and PPS from MediaCodec output format.
2. Ensure SPS and PPS use Annex B start codes.
3. Send CODEC_CONFIG before the first VIDEO_FRAME.
4. Send encoded frames as VIDEO_FRAME packets.
5. Preserve the original presentation timestamp.
6. Set KEYFRAME for keyframe output buffers.
7. Send STREAM_END when the stream ends normally.

## PC receiver requirements

1. Read the 20-byte QSP header.
2. Read exactly the declared payload length.
3. Process CODEC_CONFIG before decoding frames.
4. Pass Annex B H.264 data to the decoder.
5. Preserve packet presentation timestamps.