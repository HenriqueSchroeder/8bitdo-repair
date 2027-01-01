import os
import socket
import struct

import pytest

from eightbitdo_repair import usb
from eightbitdo_repair.errors import RepairError


def plug(sysfs, name, pid, product="Pad", vendor="2dc8"):
    path = sysfs / name
    (path / f"{name}:1.0" / "0003:X" / "hidraw" / "hidraw7").mkdir(parents=True)
    values = {"idVendor": vendor, "idProduct": pid, "product": product}
    for key, value in (values | {"busnum": "3", "devnum": "18"}).items():
        (path / key).write_text(value + "\n")


def test_finds_the_device_and_its_nodes(tmp_path):
    plug(tmp_path, "3-1", "3109")
    plug(tmp_path, "3-2", "3109", vendor="046d")
    device = usb.find(0x3109, sysfs=tmp_path)
    assert device.hidraw == "/dev/hidraw7"
    assert device.usb_node == "/dev/bus/usb/003/018"


def test_product_name_tells_the_controller_from_the_receiver(tmp_path):
    plug(tmp_path, "3-1", "3106", product="Receiver")
    assert usb.find(0x3106, "Controller", tmp_path) is None


def test_two_equal_devices_are_refused(tmp_path):
    plug(tmp_path, "3-1", "3109")
    plug(tmp_path, "3-2", "3109")
    with pytest.raises(RepairError, match="leave only one"):
        usb.find(0x3109, sysfs=tmp_path)


@pytest.fixture
def wire(monkeypatch):
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    monkeypatch.setattr(usb, "_open", lambda node: os.dup(ours.fileno()))
    monkeypatch.setattr(usb.Device, "hidraw", "/dev/hidraw7")
    yield theirs
    ours.close()
    theirs.close()


def test_exchange_drops_stale_reports_and_pads_the_command(tmp_path, wire):
    wire.send(b"\x02stale")
    with usb.Hid(usb.Device(tmp_path, 0x3109, "")) as channel:
        assert channel.exchange(b"\x81\x31", lambda r: True, tries=1) is None
    assert wire.recv(128) == b"\x81\x31" + bytes(62)


def test_failed_knock_says_why_and_gives_the_gamepad_back(monkeypatch, tmp_path, capsys):
    plug(tmp_path, "3-1", "3106")
    calls = []

    def ioctl(fd, request, argument):
        if request == usb.USBDEVFS_IOCTL:
            request = struct.unpack("@iiP", argument)[1]
        calls.append(request)
        if request == usb.USBDEVFS_BULK:
            raise OSError("pipe broke")

    monkeypatch.setattr(usb.fcntl, "ioctl", ioctl)
    monkeypatch.setattr(usb.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(usb, "_open", lambda node: os.open(os.devnull, os.O_RDWR))
    assert not usb.knock(usb.find(0x3106, sysfs=tmp_path), lambda: False)
    # The kernel refuses to reattach a driver while the interface is still claimed.
    assert calls[-2:] == [usb.USBDEVFS_RELEASEINTERFACE, usb.USBDEVFS_CONNECT]
    assert "pipe broke" in capsys.readouterr().out
