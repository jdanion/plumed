"""Turn Philips SpeechMike buttons into F21-F23 key presses for Plumed (Windows).

Plumed already accepts F21-F24 as shortcuts and polls the keyboard state, so
holding a button holds the key: push-to-talk works. Nothing is sent anywhere.

Reports of the vendor interface (usage page ffa0), learned with sniff.py on a
SpeechMike III (0911:0c1c): 9 bytes, byte 0 = 0x80, bytes 7-8 = bit mask of
the buttons held (all zero on release), each report sent twice.

Usage (SpeechExec and Dragon closed):
    pip install hidapi
    python scripts/speechmike/bridge.py --setup   # once: choose the buttons
    python scripts/speechmike/bridge.py           # leave it running
Then, in Plumed, Settings > Shortcuts: click a shortcut and press its button.

Start with Windows, without a console: `scripts\\speechmike\\build-exe.bat` builds
plumed-speechmike.exe (PyInstaller) into the Startup folder and launches it.
To change the buttons, run --setup again: the exe reads the file at startup.
"""

import argparse
import ctypes
import json
import time
from pathlib import Path

import hid

PHILIPS_VENDOR_ID = 0x0911
VENDOR_USAGE_PAGE = 0xFFA0
BUTTON_REPORT = 0x80
CONFIG_PATH = Path.home() / ".plumed-speechmike.json"
SETUP_TIMEOUT_SECS = 10
RECONNECT_SECS = 2

# Action -> (virtual key, key name in Plumed, what to bind it to in Plumed).
ACTIONS = {
    "dictate": (0x84, "F21", "start dictating"),
    "paste_last": (0x85, "F22", "paste the last transcript"),
    "cancel": (0x86, "F23", "cancel the recording"),
}
KEYEVENTF_KEYUP = 0x0002


def open_speechmike():
    """Returns the open vendor interface, or None when no SpeechMike is there."""
    for info in hid.enumerate(PHILIPS_VENDOR_ID):
        if info["usage_page"] != VENDOR_USAGE_PAGE:
            continue
        device = hid.device()
        try:
            device.open_path(info["path"])
        except OSError:
            continue
        return device
    return None


def button_mask(report):
    """Buttons held, e.g. [0x80, 0,0,0, 0x3c,0x34, 0, 0x02,0x00] -> 0x0200.

    None for anything that is not a button report.
    """
    if len(report) < 9 or report[0] != BUTTON_REPORT:
        return None
    return (report[7] << 8) | report[8]


def set_key(virtual_key, down):
    flags = 0 if down else KEYEVENTF_KEYUP
    ctypes.windll.user32.keybd_event(virtual_key, 0, flags, 0)


def wait_for_press(device, timeout_secs):
    """The mask of the next button pressed, once released; None on timeout."""
    deadline = time.monotonic() + timeout_secs
    pressed = 0
    while time.monotonic() < deadline:
        mask = button_mask(device.read(64, 200))
        if mask is None:
            continue
        if mask != 0:
            pressed |= mask
        elif pressed != 0:
            return pressed
    return None


def setup(device):
    buttons = {}
    for action, (_, key, purpose) in ACTIONS.items():
        print(f"Press the button to {purpose} ({key}), "
              f"or wait {SETUP_TIMEOUT_SECS} s to skip it...", flush=True)
        mask = wait_for_press(device, SETUP_TIMEOUT_SECS)
        if mask is None:
            print("  skipped")
        elif mask in buttons.values():
            print("  already used by another action, skipped")
        else:
            buttons[action] = mask
            print(f"  button {mask:04x}")
    CONFIG_PATH.write_text(json.dumps(buttons, indent=2), encoding="utf-8")
    print(f"Saved to {CONFIG_PATH}")


def run(buttons):
    held = set()
    try:
        while True:
            device = open_speechmike()
            if device is None:
                time.sleep(RECONNECT_SECS)
                continue
            print("SpeechMike connected", flush=True)
            try:
                while True:
                    mask = button_mask(device.read(64, 500))
                    if mask is None:
                        continue
                    for action, button in buttons.items():
                        down = mask & button == button
                        if down == (action in held):
                            continue
                        set_key(ACTIONS[action][0], down)
                        (held.add if down else held.discard)(action)
            except OSError:
                print("SpeechMike disconnected", flush=True)
            finally:
                # Never leave a key held: Plumed would keep recording.
                for action in held:
                    set_key(ACTIONS[action][0], False)
                held.clear()
                device.close()
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--setup", action="store_true",
                        help="choose which button does what, then exit")
    args = parser.parse_args()

    if args.setup:
        device = open_speechmike()
        if device is None:
            raise SystemExit("No SpeechMike found (is SpeechExec or Dragon using it?)")
        setup(device)
        return

    if not CONFIG_PATH.exists():
        raise SystemExit("Run it once with --setup to choose the buttons")
    saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    buttons = {action: mask for action, mask in saved.items() if action in ACTIONS}
    for action, mask in buttons.items():
        print(f"button {mask:04x} -> {ACTIONS[action][1]} ({ACTIONS[action][2]})")
    run(buttons)


if __name__ == "__main__":
    main()
