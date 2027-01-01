"""Pairing commands, as sent by the official 8BitDo Ultimate PairTools."""

import struct
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol as Interface

from .errors import RepairError

ADDRESS_SIZE = 6
IDLE = bytes.fromhex("8131040001")


class Channel(Interface):
    def exchange(
        self, command: bytes, accept: Callable[[bytes], bool], tries: int = 10
    ) -> bytes | None: ...


@dataclass(frozen=True)
class Addresses:
    receiver: bytes
    controller: bytes | None = None  # None when the protocol does not need it


class Protocol(Interface):
    def read(self, controller: Channel, receiver: Channel) -> Addresses: ...

    def pair(self, controller: Channel, receiver: Channel, addresses: Addresses) -> None: ...


def made_for(receiver: Channel) -> int:
    """Asks the receiver which controller it belongs to."""
    reply = receiver.exchange(IDLE, lambda r: len(r) >= 24 and r[0] == 2)
    if reply is None:
        raise RepairError("receiver: no answer to the idle command")
    return int.from_bytes(reply[22:24], "little")


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def checked(address: bytes, side: str) -> bytes:
    if len(address) != ADDRESS_SIZE or address in (bytes(6), b"\xff" * 6):
        raise RepairError(f"{side}: invalid address {address.hex()!r}, nothing was written")
    return address


class LinkKey:
    """Each side stores the other's address and a key that is the same for everyone."""

    READ = bytes.fromhex("81170604")
    WRITE = bytes.fromhex("812906")
    KEY = bytes.fromhex("a121384000e1addde778aa07750b8040")

    def read(self, controller: Channel, receiver: Channel) -> Addresses:
        return Addresses(
            receiver=self._address(receiver, "receiver"),
            controller=self._address(controller, "controller"),
        )

    def pair(self, controller: Channel, receiver: Channel, addresses: Addresses) -> None:
        if addresses.controller is None:
            raise RepairError("controller: address missing, nothing was written")
        commands = (
            ("controller", controller, self.command(addresses.receiver)),
            ("receiver", receiver, self.command(addresses.controller)),
        )
        for side, channel, command in commands:
            if channel.exchange(command, lambda r: len(r) > 2 and r[2] == 5, tries=20) is None:
                raise RepairError(f"{side}: write not acknowledged, run the command again")

    def command(self, address: bytes) -> bytes:
        header = struct.pack("<HHHHII", 1, 0, ADDRESS_SIZE, crc16(address), ADDRESS_SIZE, 0)
        return self.WRITE + header + address + self.KEY + bytes(2)

    def _address(self, channel: Channel, side: str) -> bytes:
        reply = channel.exchange(self.READ, lambda r: len(r) >= 24 and r[1] == 6 and r[4] == 4)
        if reply is None:
            raise RepairError(f"{side}: no answer to the address command")
        return checked(reply[18:24], side)


class AddressOnly:
    """Only the controller is written: it stores the address of the receiver."""

    READ = bytes.fromhex("810066aa63")
    WRITE = bytes.fromhex("810066aa64")

    def read(self, controller: Channel, receiver: Channel) -> Addresses:
        # PairTools looks for 02 63 <address> after dropping the report id.
        reply = receiver.exchange(self.READ, lambda r: len(r) >= 9 and r[1:3] == b"\x02\x63")
        if reply is None:
            raise RepairError("receiver: no answer to the address command")
        return Addresses(receiver=checked(reply[3:9], "receiver"))

    def pair(self, controller: Channel, receiver: Channel, addresses: Addresses) -> None:
        command = self.WRITE + addresses.receiver
        if controller.exchange(command, lambda r: r[1:3] == b"\x02\x64", tries=20) is None:
            raise RepairError("controller: write not acknowledged, run the command again")
