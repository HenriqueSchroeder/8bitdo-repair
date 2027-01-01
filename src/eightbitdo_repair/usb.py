"""Finds 8BitDo devices in sysfs and talks to them. 64-bit Linux only."""

import contextlib
import ctypes
import fcntl
import os
import select
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

from .errors import RepairError

VENDOR = 0x2DC8
SYSFS = Path("/sys/bus/usb/devices")
REPORT_SIZE = 64

# linux/usbdevice_fs.h
USBDEVFS_BULK = 0xC0185502
USBDEVFS_CLAIMINTERFACE = 0x8004550F
USBDEVFS_RELEASEINTERFACE = 0x80045510
USBDEVFS_IOCTL = 0xC0105512
USBDEVFS_DISCONNECT = 0x5516
USBDEVFS_CONNECT = 0x5517

XBOX_ENDPOINT = 2
# Xbox initialization followed by a rumble pattern the firmware recognizes.
# Documented by github.com/s8n/ultimatecontroller-rs.
CONFIG_KNOCK = tuple(
    bytes.fromhex(step)
    for step in (
        "010302",
        "020803",
        "010302",
        "010306",
        "0008000100000000",
        "0008000001000000",
        "0008000101000000",
        "0008000501000000",
        "0008000000000000",
    )
)


@dataclass(frozen=True)
class Device:
    path: Path
    pid: int
    product: str

    @property
    def usb_node(self) -> str:
        bus, number = (int((self.path / name).read_text()) for name in ("busnum", "devnum"))
        return f"/dev/bus/usb/{bus:03d}/{number:03d}"

    @property
    def hidraw(self) -> str | None:
        nodes = sorted(self.path.glob("*:*/*/hidraw/hidraw*"))
        return f"/dev/{nodes[0].name}" if nodes else None


def _text(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""  # unplugged while being read


def devices(sysfs: Path = SYSFS) -> list[Device]:
    return [
        Device(path, int(_text(path / "idProduct") or "0", 16), _text(path / "product"))
        for path in sorted(sysfs.glob("*"))
        if _text(path / "idVendor") == f"{VENDOR:04x}"
    ]


def find(pid: int, product: str | None = None, sysfs: Path = SYSFS) -> Device | None:
    found = [d for d in devices(sysfs) if d.pid == pid and product in (None, d.product)]
    if len(found) > 1:
        raise RepairError(f"{len(found)} devices with id {VENDOR:04x}:{pid:04x}: leave only one")
    return found[0] if found else None


def _open(node: str) -> int:
    try:
        return os.open(node, os.O_RDWR)
    except PermissionError:
        raise RepairError(
            f"no permission to open {node}: install the udev rule (see README) or use sudo"
        ) from None


class Hid:
    def __init__(self, device: Device) -> None:
        if device.hidraw is None:
            raise RepairError(f"{VENDOR:04x}:{device.pid:04x} has no hidraw node")
        self._fd = _open(device.hidraw)

    def __enter__(self) -> "Hid":
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        os.close(self._fd)

    def exchange(
        self, command: bytes, accept: Callable[[bytes], bool], tries: int = 10
    ) -> bytes | None:
        while self._readable(0):
            os.read(self._fd, REPORT_SIZE)
        for _ in range(tries):
            os.write(self._fd, command.ljust(REPORT_SIZE, b"\0"))
            deadline = time.monotonic() + 0.1
            while self._readable(max(0.0, deadline - time.monotonic())):
                reply = os.read(self._fd, REPORT_SIZE)
                if accept(reply):
                    return reply
        return None

    def _readable(self, timeout: float) -> bool:
        return bool(select.select([self._fd], [], [], timeout)[0])


def knock(device: Device, arrived: Callable[[], bool]) -> bool:
    """Asks a controller in Xbox mode to enter configuration mode. Stores nothing."""
    fd = _open(device.usb_node)
    try:
        _driver(fd, USBDEVFS_DISCONNECT)
        try:
            fcntl.ioctl(fd, USBDEVFS_CLAIMINTERFACE, struct.pack("I", 0))
            for step in CONFIG_KNOCK:
                _bulk(fd, step)
                time.sleep(0.015)
        except OSError as error:
            # Expected when the controller leaves the bus in the middle.
            print(f"  usb: {error}")
        for _ in range(8):
            time.sleep(0.5)
            if arrived():
                time.sleep(1.5)  # hidraw node and its permissions
                return True
        return False
    finally:
        # The kernel refuses to reattach a driver while the interface is claimed.
        with contextlib.suppress(OSError):
            fcntl.ioctl(fd, USBDEVFS_RELEASEINTERFACE, struct.pack("I", 0))
        _driver(fd, USBDEVFS_CONNECT)
        os.close(fd)


def _driver(fd: int, code: int) -> None:
    try:
        fcntl.ioctl(fd, USBDEVFS_IOCTL, bytearray(struct.pack("@iiP", 0, code, 0)))
    except OSError:
        pass  # no driver bound, or the device is gone


def _bulk(fd: int, data: bytes) -> None:
    buffer = ctypes.create_string_buffer(data, len(data))
    request = struct.pack("@IIIP", XBOX_ENDPOINT, len(data), 1000, ctypes.addressof(buffer))
    fcntl.ioctl(fd, USBDEVFS_BULK, bytearray(request))
