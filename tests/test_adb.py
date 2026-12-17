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



def test_parse_devices_with_no_permissions_state():
    devices = parse_devices(
        "List of devices attached\nphone-serial no permissions (user denied access)\n"
    )

    assert devices == [
        AndroidDevice(
            "phone-serial",
            "no permissions",
            "(user denied access)",
        )
    ]


def test_device_display_statuses():
    assert AndroidDevice("serial", "device").display_status == "Connected"
    assert "allow USB debugging" in AndroidDevice(
        "serial", "unauthorized"
    ).display_status
    assert AndroidDevice("serial", "offline").display_status == "Offline"
    assert AndroidDevice(
        "serial", "no permissions"
    ).display_status == "USB permission denied"
