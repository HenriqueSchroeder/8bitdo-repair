"""Re-pairs an 8BitDo controller with its 2.4G receiver."""

import argparse
import sys

from . import usb
from .errors import RepairError
from .models import MODELS, Model
from .protocols import IDLE, made_for

KNOCK_ATTEMPTS = 5


def detect() -> tuple[Model, usb.Device]:
    """The receiver says which controller it was made for, so nobody has to choose."""
    for pid in dict.fromkeys(model.receiver_pid for model in MODELS):
        receiver = usb.find(pid)
        if receiver is None:
            continue
        with usb.Hid(receiver) as channel:
            target = made_for(channel)
        for model in MODELS:
            if (model.receiver_pid, model.made_for) == (pid, target):
                return model, receiver
        raise RepairError(
            f"receiver made for an unknown controller ({target:04x}), nothing was written. "
            "Run '8bitdo-repair report' and open an issue"
        )
    raise RepairError("receiver not found: plug it in with no controller connected to it")


def controller_of(model: Model) -> usb.Device:
    controller = usb.find(model.controller_pid)
    if controller is None and model.xbox_mode:
        controller = leave_xbox_mode(model)
    if controller is None:
        raise RepairError(f"{model.name} not found: {model.wiring}")
    return controller


def leave_xbox_mode(model: Model) -> usb.Device | None:
    assert model.xbox_mode
    for attempt in range(1, KNOCK_ATTEMPTS + 1):
        device = usb.find(model.xbox_mode.pid, model.xbox_mode.product)
        if device is None:
            return None
        print(f"switching the controller to configuration mode, attempt {attempt}")
        if usb.knock(device, lambda: usb.find(model.controller_pid) is not None):
            return usb.find(model.controller_pid)
    raise RepairError("the controller did not enter configuration mode: replug it and try again")


def repair(write: bool, allow_untested: bool) -> None:
    model, receiver_device = detect()
    print(f"receiver: {model.name}")
    if write and not model.tested and not allow_untested:
        raise RepairError(
            f"{model.name} was never tested with this tool, nothing was written. "
            "Add --untested to try it, and please report the result"
        )
    controller_device = controller_of(model)
    with usb.Hid(controller_device) as controller, usb.Hid(receiver_device) as receiver:
        addresses = model.protocol.read(controller, receiver)
        print(f"receiver address: {addresses.receiver.hex(':')}")
        if addresses.controller:
            print(f"controller address: {addresses.controller.hex(':')}")
        if write:
            model.protocol.pair(controller, receiver, addresses)
            print("paired: unplug the cable, replug the receiver and turn the controller on")


def report() -> None:
    """Facts needed to add a controller. Serial numbers stay out: they hold the address."""
    found = usb.devices()
    if not found:
        raise RepairError("no 8BitDo device found")
    receivers = {model.receiver_pid for model in MODELS}
    for device in found:
        print(f"{usb.VENDOR:04x}:{device.pid:04x} {device.product!r}")
        for interface in sorted(device.path.glob("*:*")):
            ids = [
                (interface / name).read_text().strip()
                for name in ("bInterfaceClass", "bInterfaceSubClass", "bInterfaceProtocol")
            ]
            print(f"  interface {interface.name.rpartition('.')[2]}: {'/'.join(ids)}")
            for descriptor in sorted(interface.glob("*/report_descriptor")):
                print(f"  report descriptor: {descriptor.read_bytes().hex()}")
        if device.pid in receivers and device.hidraw:
            try:
                with usb.Hid(device) as channel:
                    reply = channel.exchange(IDLE, lambda r: r[0] == 2)
                print(f"  idle reply: {reply.hex() if reply else 'none'}")
            except RepairError as error:
                print(f"  idle reply: {error}")


def udev_rule() -> str:
    """Gives the logged-in user access to the ids in the table, and nothing else."""
    pids: set[int] = set()
    for model in MODELS:
        pids |= {model.controller_pid, model.receiver_pid}
        if model.xbox_mode:
            pids.add(model.xbox_mode.pid)
    ids = "|".join(f"{pid:04x}" for pid in sorted(pids))
    vendor = f"{usb.VENDOR:04x}"
    return (
        f'SUBSYSTEM=="usb", ATTR{{idVendor}}=="{vendor}", ATTR{{idProduct}}=="{ids}", '
        'TAG+="uaccess"\n'
        f'KERNEL=="hidraw*", ATTRS{{idVendor}}=="{vendor}", ATTRS{{idProduct}}=="{ids}", '
        'TAG+="uaccess"'
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="8bitdo-repair", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("models", help="list the supported controllers")
    commands.add_parser("read", help="show the addresses, write nothing")
    pair = commands.add_parser("pair", help="pair the controller with the receiver")
    pair.add_argument("--untested", action="store_true", help="allow a model nobody tested yet")
    commands.add_parser("report", help="describe the plugged devices, to add a new controller")
    commands.add_parser("udev-rule", help="print the udev rule that removes the need for sudo")
    options = parser.parse_args(argv)
    try:
        if options.command == "models":
            for model in MODELS:
                print(f"{model.name}: {'tested' if model.tested else 'untested'}")
        elif options.command == "report":
            report()
        elif options.command == "udev-rule":
            print(udev_rule())
        else:
            repair(options.command == "pair", getattr(options, "untested", False))
    except (RepairError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
