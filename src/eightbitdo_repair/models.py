"""Supported controllers. Adding one starts here: see CONTRIBUTING.md."""

from dataclasses import dataclass

from .protocols import AddressOnly, LinkKey, Protocol


@dataclass(frozen=True)
class XboxMode:
    """Wired id of a controller that must leave Xbox mode before it can be paired."""

    pid: int
    product: str  # the receiver can show up with the same id, under another name


@dataclass(frozen=True)
class Model:
    name: str
    controller_pid: int  # wired, ready to take pairing commands
    receiver_pid: int  # plugged in, no controller connected
    made_for: int  # id the receiver reports in its idle reply
    protocol: Protocol
    wiring: str
    xbox_mode: XboxMode | None = None
    tested: bool = False  # True only after a pairing on real hardware


MODELS = (
    Model(
        name="Ultimate Bluetooth (80NA)",
        controller_pid=0x6007,
        receiver_pid=0x3109,
        made_for=0x6007,
        protocol=LinkKey(),
        wiring="connect the controller by cable, with the mode switch on 2.4G",
        xbox_mode=XboxMode(pid=0x3106, product="8BitDo Ultimate Controller"),
        tested=True,
    ),
    Model(
        name="Ultimate 2.4G",
        controller_pid=0x3012,
        receiver_pid=0x3109,
        made_for=0x3013,
        protocol=AddressOnly(),
        wiring="connect the controller by cable, with the mode switch on D",
    ),
)
