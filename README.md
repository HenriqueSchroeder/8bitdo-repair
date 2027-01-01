# 8bitdo-repair

Re-pairs an 8BitDo controller with its 2.4G receiver, on Linux.

Use it when the controller works by cable but no longer connects through the receiver: the LEDs keep blinking and `lsusb` keeps showing the receiver as `2dc8:3109`. Controller and receiver each remember who they belong to, and that memory can be lost. 8BitDo's own tool to restore it, PairTools, is Windows only.

This is an unofficial project, not affiliated with 8BitDo.

## Supported controllers

| Controller | Status |
| :--- | :--- |
| Ultimate Bluetooth (80NA) | Tested with the script this tool grew from, which sends the same commands. This release has not been run on hardware yet |
| Ultimate 2.4G | Untested: commands taken from PairTools, needs someone with the hardware |

Have another one? See [CONTRIBUTING.md](CONTRIBUTING.md).

## Usage

Requires 64-bit Linux, Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/HenriqueSchroeder/8bitdo-repair
cd 8bitdo-repair
```

Allow access to the devices without `sudo`, then replug them:

```sh
uv run 8bitdo-repair udev-rule | sudo tee /etc/udev/rules.d/70-8bitdo-repair.rules
sudo udevadm control --reload-rules
```

1. Plug the receiver in.
2. Connect the controller to the same computer by cable, with the mode switch on 2.4G (Ultimate Bluetooth) or D (Ultimate 2.4G).
3. Run:

   ```sh
   uv run 8bitdo-repair read   # shows the addresses, writes nothing
   uv run 8bitdo-repair pair
   ```

4. Unplug the cable, replug the receiver and turn the controller on.

The model is detected from the receiver. An untested model needs `pair --untested`.

## Good to know

- `pair` overwrites the current pairing, which cannot be read or restored. Firmware and button profiles are not touched.
- The Ultimate Bluetooth has to enter a configuration mode first. It may take a few attempts, and the tool retries by itself. Replugging the cable brings it back to normal.
- `read` prints the radio addresses of your devices. Use `report` when opening an issue: it leaves addresses and serial numbers out.

## Credits

- Pairing commands, including the fixed key every Ultimate Bluetooth shares: observed in the official 8BitDo Ultimate PairTools.
- Configuration mode sequence: [ultimatecontroller-rs](https://github.com/s8n/ultimatecontroller-rs), which also edits profiles, macros and sticks.

## License

[MIT](LICENSE)
