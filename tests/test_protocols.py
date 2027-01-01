import pytest

from eightbitdo_repair.errors import RepairError
from eightbitdo_repair.protocols import Addresses, AddressOnly, LinkKey, made_for

CONTROLLER = bytes.fromhex("a1a2a3a4a5a6")
RECEIVER = bytes.fromhex("b1b2b3b4b5b6")


class FakeChannel:
    """Answers each command prefix with a fixed reply, and records what it got."""

    def __init__(self, replies):
        self.replies = replies
        self.sent = []

    def exchange(self, command, accept, tries=10):
        self.sent.append(command)
        for prefix, reply in self.replies.items():
            if command.startswith(prefix):
                reply = reply.ljust(64, b"\0")
                return reply if accept(reply) else None
        return None


def link_key_side(address, ack=True):
    replies = {LinkKey.READ: bytes.fromhex("0206050004000600") + bytes(10) + address}
    if ack:
        replies[LinkKey.WRITE] = bytes.fromhex("020405")
    return FakeChannel(replies)


def writes(channel, protocol):
    return [command for command in channel.sent if command.startswith(protocol.WRITE)]


def test_receiver_says_which_controller_it_was_made_for():
    reply = bytes.fromhex("02040400000106004cf006000000000000006700008007600000")
    assert made_for(FakeChannel({b"\x81\x31": reply})) == 0x6007


def test_silent_receiver_is_an_error():
    with pytest.raises(RepairError):
        made_for(FakeChannel({}))


def test_link_key_command_layout():
    command = LinkKey().command(bytes.fromhex("010203040506"))
    assert command.hex() == (
        "812906" "0100" "0000" "0600" "badd" "06000000" "00000000"
        "010203040506" "a121384000e1addde778aa07750b8040" "0000"
    )  # fmt: skip


def test_link_key_writes_each_address_into_the_other_side():
    protocol, controller, receiver = LinkKey(), link_key_side(CONTROLLER), link_key_side(RECEIVER)
    addresses = protocol.read(controller, receiver)
    assert addresses == Addresses(receiver=RECEIVER, controller=CONTROLLER)
    assert not writes(controller, protocol) + writes(receiver, protocol)

    protocol.pair(controller, receiver, addresses)
    assert writes(controller, protocol) == [protocol.command(RECEIVER)]
    assert writes(receiver, protocol) == [protocol.command(CONTROLLER)]


def test_link_key_stops_when_the_controller_does_not_confirm():
    protocol = LinkKey()
    controller, receiver = link_key_side(CONTROLLER, ack=False), link_key_side(RECEIVER)
    with pytest.raises(RepairError, match="controller"):
        protocol.pair(controller, receiver, protocol.read(controller, receiver))
    assert not writes(receiver, protocol)


@pytest.mark.parametrize("blank", [bytes(6), b"\xff" * 6])
def test_blank_address_is_refused(blank):
    with pytest.raises(RepairError, match="invalid address"):
        LinkKey().read(link_key_side(CONTROLLER), link_key_side(blank))


def test_address_only_writes_just_the_controller():
    protocol = AddressOnly()
    receiver = FakeChannel({protocol.READ: b"\x02\x02\x63" + RECEIVER})
    controller = FakeChannel({protocol.WRITE: b"\x02\x02\x64"})
    addresses = protocol.read(controller, receiver)
    protocol.pair(controller, receiver, addresses)
    assert controller.sent == [protocol.WRITE + RECEIVER]
    assert receiver.sent == [protocol.READ]
