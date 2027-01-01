# Contributing

## Adding a controller

You need the controller and its receiver.

1. Plug in the receiver, connect the controller by cable and run `uv run 8bitdo-repair report`. It writes nothing to the devices and leaves serial numbers out. Repeat for each position of the mode switch: the USB id changes.
2. Open an issue with the output. If you do not write code, that is already enough to start.
3. Add an entry to `MODELS` in `src/eightbitdo_repair/models.py`:

   | Field | Where it comes from |
   | :--- | :--- |
   | `controller_pid` | id of the wired controller when it accepts pairing commands |
   | `receiver_pid` | id of the receiver with no controller connected |
   | `made_for` | bytes 22 and 23 (little endian) of the receiver's `idle reply` |
   | `xbox_mode` | only if the wired controller shows up as an Xbox pad first |
   | `protocol` | `LinkKey()` or `AddressOnly()` |

4. Try `read`. If the addresses look right, try `pair --untested`.
5. Once the controller connects through the receiver, set `tested=True` and say in the pull request which firmware you used.

Detection, the udev rule and the `models` command follow the table. Update the README table too.

If neither protocol answers, the controller uses another one: add a class with `read` and `pair` to `protocols.py`. Take the commands from an official tool for that model. Do not guess write commands, they can leave the device unusable.

## Checks

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

The tests use fake devices and need no hardware.
