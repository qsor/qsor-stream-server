from qsor_stream_server.adb import AndroidDevice, parse_devices


def test_parse_devices_with_multiple_states():
    output = """List of devices attached
R58M123456A device product:foo model:Pixel_7
emulator-5554 device product:sdk_gphone
ZX1G22 unauthorized usb:1-2
offline-serial offline
"""
    devices = parse_devices(output)

    assert devices == [
        AndroidDevice("R58M123456A", "device", "product:foo model:Pixel_7"),
        AndroidDevice("emulator-5554", "device", "product:sdk_gphone"),
        AndroidDevice("ZX1G22", "unauthorized", "usb:1-2"),
        AndroidDevice("offline-serial", "offline", ""),
    ]


def test_parse_devices_empty_output():
    assert parse_devices("List of devices attached\n\n") == []


def test_device_ready_state():
    assert AndroidDevice("serial", "device").is_ready
    assert not AndroidDevice("serial", "unauthorized").is_ready
