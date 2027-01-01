from contextlib import nullcontext

import pytest

from eightbitdo_repair import cli, usb
from eightbitdo_repair.protocols import Addresses


class Spy:
    def __init__(self):
        self.paired = []

    def read(self, controller, receiver):
        return Addresses(receiver=b"\x01" * 6)

    def pair(self, controller, receiver, addresses):
        self.paired.append(addresses)


@pytest.fixture
def bench(monkeypatch, tmp_path):
    """Everything plugged in, with a receiver that answers what the test asks for."""

    def setup(tested=True, answer=0x0001, plugged=(0x0001, 0x0002)):
        spy = Spy()
        model = cli.Model("Pad", 0x0001, 0x0002, 0x0001, spy, "plug it", tested=tested)
        monkeypatch.setattr(cli, "MODELS", (model,))
        monkeypatch.setattr(cli, "made_for", lambda channel: answer)
        monkeypatch.setattr(usb, "Hid", lambda device: nullcontext(device))
        monkeypatch.setattr(
            usb,
            "find",
            lambda pid, product=None: usb.Device(tmp_path, pid, "") if pid in plugged else None,
        )
        return spy

    return setup


def test_pair_writes_and_read_does_not(bench):
    spy = bench()
    assert cli.main(["read"]) == 0
    assert not spy.paired
    assert cli.main(["pair"]) == 0
    assert len(spy.paired) == 1


def test_untested_model_needs_an_explicit_flag(bench, capsys):
    spy = bench(tested=False)
    assert cli.main(["pair"]) == 1
    assert not spy.paired
    assert "--untested" in capsys.readouterr().err
    assert cli.main(["pair", "--untested"]) == 0
    assert len(spy.paired) == 1


def test_unknown_receiver_is_refused_even_with_the_flag(bench, capsys):
    spy = bench(answer=0xBEEF)
    assert cli.main(["pair", "--untested"]) == 1
    assert not spy.paired
    assert "beef" in capsys.readouterr().err


def test_missing_controller_explains_how_to_wire_it(bench, capsys):
    bench(plugged=(0x0002,))
    assert cli.main(["pair"]) == 1
    assert "plug it" in capsys.readouterr().err


def test_report_leaves_the_serial_number_out(monkeypatch, tmp_path, capsys):
    path = tmp_path / "3-1"
    path.mkdir()
    for name, value in {"idVendor": "2dc8", "idProduct": "9999", "serial": "SECRET"}.items():
        (path / name).write_text(value)
    found = usb.devices(tmp_path)
    monkeypatch.setattr(usb, "devices", lambda: found)
    assert cli.main(["report"]) == 0
    output = capsys.readouterr().out
    assert "2dc8:9999" in output
    assert "SECRET" not in output


def test_udev_rule_covers_every_model_and_only_the_vendor(capsys):
    assert cli.main(["udev-rule"]) == 0
    rules = capsys.readouterr().out.splitlines()
    assert len(rules) == 2
    for rule in rules:
        assert '"2dc8"' in rule
        assert all(f"{model.controller_pid:04x}" in rule for model in cli.MODELS)


def test_report_goes_on_when_a_device_cannot_be_opened(monkeypatch, tmp_path, capsys):
    def refuse(device):
        raise cli.RepairError("no permission")

    monkeypatch.setattr(usb.Device, "hidraw", "/dev/hidraw7")
    found = [usb.Device(tmp_path, 0x3109, "Receiver"), usb.Device(tmp_path, 0x9999, "Pad")]
    monkeypatch.setattr(usb, "devices", lambda: found)
    monkeypatch.setattr(usb, "Hid", refuse)
    assert cli.main(["report"]) == 0
    output = capsys.readouterr().out
    assert "no permission" in output
    assert "2dc8:9999" in output
