#!/usr/bin/env python3
"""
Alienware M16 R1 RGB controller.

Commands:
  rgb <color>                  - Set everything (logo, tron strips, keyboard) at once
  cycle [seconds]              - Color cycle on all devices (seconds per full cycle, default 120)
  elc <zone|all> <color>       - Set ELC zone (tron_bottom, tron_top, logo)
  kb  <color>                  - Set all keyboard keys to one color

Colors: red, green, blue, cyan, magenta, yellow, white, black,
        bright_red, bright_green, ... or R G B integers (0-255)

Examples:
  python3 alienware-rgb.py rgb red
  python3 alienware-rgb.py rgb 255 0 0
  python3 alienware-rgb.py cycle
  python3 alienware-rgb.py elc logo green
  python3 alienware-rgb.py kb cyan
"""

import sys
import fcntl
import colorsys
import time

# ─── Terminal colors (Nord, from ~/.config/alacritty/alacritty.toml) ─────────

COLORS = {
    # normal
    "black":   (0x3B, 0x42, 0x52),
    "red":     (0xBF, 0x61, 0x6A),
    "green":   (0xA3, 0xBE, 0x8C),
    "yellow":  (0xEB, 0xCB, 0x8B),
    "blue":    (0x81, 0xA1, 0xC1),
    "magenta": (0xB4, 0x8E, 0xAD),
    "cyan":    (0x88, 0xC0, 0xD0),
    "white":   (0xE5, 0xE9, 0xF0),
    # bright
    "bright_black":   (0x4C, 0x56, 0x6A),
    "bright_red":     (0xBF, 0x61, 0x6A),
    "bright_green":   (0xA3, 0xBE, 0x8C),
    "bright_yellow":  (0xEB, 0xCB, 0x8B),
    "bright_blue":    (0x81, 0xA1, 0xC1),
    "bright_magenta": (0xB4, 0x8E, 0xAD),
    "bright_cyan":    (0x8F, 0xBC, 0xBB),
    "bright_white":   (0xEC, 0xEF, 0xF4),
    # primary
    "background": (0x2E, 0x34, 0x40),
    "foreground": (0xD8, 0xDE, 0xE9),
}

# ─── ELC (hidraw7) ────────────────────────────────────────────────────────────

ELC_DEVICE = "/dev/hidraw7"
ELC_REPORT_SIZE = 33  # no Report ID in descriptor

ELC_ZONES = {
    "tron_bottom": 0,
    "tron_top":    1,
    "logo":        2,
    # power (zone 4) intentionally excluded — managed by alienware_wmi for low-battery alerts
}

_ELC_ZONE_IDS   = list(ELC_ZONES.values())
_ELC_ZONE_NAMES = {v: k for k, v in ELC_ZONES.items()}  # reverse lookup


def elc_pkt(*data) -> bytes:
    pkt = bytearray(ELC_REPORT_SIZE)
    for i, v in enumerate(data):
        pkt[i] = v
    return bytes(pkt)


def elc_control(ctrl_type: int, ctrl_id: int = 0xFF) -> bytes:
    # COMMV4_control: [0x03, 0x21, 0x00, type, 0x00, id, ...]
    # type: 1=start new, 2=finish+save, 4=remove, 5=play, 6=set default
    return elc_pkt(0x03, 0x21, 0x00, ctrl_type, 0x00, ctrl_id)


def elc_color_sel(zone_id: int) -> bytes:
    # COMMV4_colorSel: [0x03, 0x23, loop=1, 0x00, count=1, zone_id, ...]
    return elc_pkt(0x03, 0x23, 0x01, 0x00, 0x01, zone_id)


def elc_color_set(r: int, g: int, b: int) -> bytes:
    # COMMV4_colorSet: [0x03, 0x24, action=0, time=0, mode=0xd0, 0, tempo=0xfa, R, G, B, ...]
    return elc_pkt(0x03, 0x24, 0x00, 0x00, 0xd0, 0x00, 0xfa, r, g, b)


def set_elc_zones(zone_colors: dict):
    """Set ELC zone colors and persist them as default."""
    with open(ELC_DEVICE, "wb") as f:
        f.write(elc_control(4, 0x61))  # remove existing program
        f.write(elc_control(1, 0x61))  # start new program
        for zone_id, (r, g, b) in zone_colors.items():
            f.write(elc_color_sel(zone_id))
            f.write(elc_color_set(r, g, b))
        f.write(elc_control(2, 0x61))  # finish and save
        f.write(elc_control(6, 0x61))  # set as default
        f.write(elc_control(5))        # play


# ─── Keyboard (hidraw6) ───────────────────────────────────────────────────────

KB_DEVICE      = "/dev/hidraw6"
KB_REPORT_SIZE = 64    # 1 (report ID 0xcc) + 63 (data)
KB_REPORT_ID   = 0xCC
KB_KEYS_PER_PKT = 15   # (64 - 4) // 4

# All M16 R1 keyboard zone indices (from alienfx-tools devices.csv)
KB_ALL_ZONES = [
     0,  1,  2,  3,  4,  5,  6,  7,  8,  9,
    10, 11, 12, 13, 14, 15, 16, 17, 18, 19,
    20, 21, 22, 23, 24, 25, 26, 27, 28, 29,
    30, 31, 32, 34, 35, 40, 42, 43, 44, 45,
    46, 47, 48, 49, 50, 51, 52, 53, 55, 60,
    61, 62, 63, 64, 65, 66, 67, 68, 69, 70,
    71, 72, 74, 80, 81, 83, 84, 85, 86, 87,
    88, 89, 90, 91, 92, 94,
    100, 101, 102, 103, 104, 106, 107, 109,
    111, 112, 114, 133, 134, 135,
]

# Pre-computed ioctl numbers
_KB_SET = (3 << 30) | (ord('H') << 8) | 0x06 | (KB_REPORT_SIZE << 16)  # HIDIOCSFEATURE(64)
_KB_GET = (3 << 30) | (ord('H') << 8) | 0x07 | (KB_REPORT_SIZE << 16)  # HIDIOCGFEATURE(64)


def kb_pkt(*data) -> bytearray:
    pkt = bytearray(KB_REPORT_SIZE)
    pkt[0] = KB_REPORT_ID
    for i, v in enumerate(data):
        pkt[i + 1] = v
    return pkt


# Pre-built static packets (same bytes every call)
_KB_RESET      = kb_pkt(0x94)
_KB_STATUS     = kb_pkt(0x93)
_KB_STATUS_BUF = kb_pkt()
_KB_BRIGHTNESS = kb_pkt(0x83, 0x38, 0x9c, 0x64)
_KB_LOOP       = kb_pkt(0x8c, 0x13)

# Pre-computed batch list (KB_ALL_ZONES never changes)
_KB_BATCHES = [
    KB_ALL_ZONES[i:i + KB_KEYS_PER_PKT]
    for i in range(0, len(KB_ALL_ZONES), KB_KEYS_PER_PKT)
]


def set_keyboard_color(r: int, g: int, b: int):
    """Set all keyboard keys to a single color."""
    with open(KB_DEVICE, "rb+") as f:
        fd = f.fileno()

        fcntl.ioctl(fd, _KB_SET, _KB_RESET)
        fcntl.ioctl(fd, _KB_SET, _KB_STATUS)
        fcntl.ioctl(fd, _KB_GET, _KB_STATUS_BUF)
        fcntl.ioctl(fd, _KB_SET, _KB_BRIGHTNESS)

        for batch in _KB_BATCHES:
            pkt = bytearray(KB_REPORT_SIZE)
            pkt[0] = KB_REPORT_ID
            pkt[1] = 0x8c
            pkt[2] = 0x02
            for i, zone_id in enumerate(batch):
                base = 4 + i * 4
                pkt[base]     = zone_id + 1
                pkt[base + 1] = r
                pkt[base + 2] = g
                pkt[base + 3] = b
            fcntl.ioctl(fd, _KB_SET, pkt)

        fcntl.ioctl(fd, _KB_SET, _KB_LOOP)


# ─── CLI ──────────────────────────────────────────────────────────────────────

def parse_rgb(args, offset=0):
    # Accept a single color name or three R G B integers
    if len(args) > offset and args[offset].lower() in COLORS:
        return COLORS[args[offset].lower()]
    try:
        r, g, b = int(args[offset]), int(args[offset+1]), int(args[offset+2])
    except (IndexError, ValueError):
        names = ", ".join(COLORS)
        print(f"Error: expected a color name ({names})\n       or R G B as integers 0-255")
        sys.exit(1)
    if not all(0 <= v <= 255 for v in (r, g, b)):
        print("Error: R G B must be 0-255")
        sys.exit(1)
    return r, g, b


def _elc_all(r, g, b):
    return {z: (r, g, b) for z in _ELC_ZONE_IDS}


def cmd_elc(args):
    if len(args) not in (2, 4):
        print("Usage: elc <zone|all> <color>  or  elc <zone|all> <R> <G> <B>")
        print(f"Zones: {', '.join(list(ELC_ZONES.keys()) + ['all'])}")
        sys.exit(1)

    zone_arg = args[0].lower()
    r, g, b = parse_rgb(args, 1)

    if zone_arg == "all":
        zone_ids = _ELC_ZONE_IDS
    elif zone_arg in ELC_ZONES:
        zone_ids = [ELC_ZONES[zone_arg]]
    else:
        print(f"Error: unknown zone '{zone_arg}'"); sys.exit(1)

    try:
        set_elc_zones({z: (r, g, b) for z in zone_ids})
        for zone_id in zone_ids:
            print(f"ELC {_ELC_ZONE_NAMES[zone_id]} -> RGB({r}, {g}, {b})")
    except (PermissionError, FileNotFoundError) as e:
        print(f"Error: {e}"); sys.exit(1)


def cmd_cycle(args):
    if len(args) > 1:
        print("Usage: cycle [seconds_per_cycle]"); sys.exit(1)
    try:
        cycle_secs = float(args[0]) if args else 120.0
    except ValueError:
        print("Error: seconds_per_cycle must be a number"); sys.exit(1)

    steps = 36
    sleep_secs = cycle_secs / steps
    hue = 0.0
    print(f"Cycling all devices ({cycle_secs:.0f}s per cycle, Ctrl+C to stop)")
    try:
        while True:
            r, g, b = (int(v * 255) for v in colorsys.hsv_to_rgb(hue, 1.0, 1.0))
            set_elc_zones(_elc_all(r, g, b))
            set_keyboard_color(r, g, b)
            hue = (hue + 1.0 / steps) % 1.0
            time.sleep(sleep_secs)
    except KeyboardInterrupt:
        print("\nStopped.")


def cmd_rgb(args):
    if len(args) not in (1, 3):
        print("Usage: rgb <color>  or  rgb <R> <G> <B>"); sys.exit(1)
    r, g, b = parse_rgb(args)
    try:
        set_elc_zones(_elc_all(r, g, b))
        print(f"ELC (logo + tron) -> RGB({r}, {g}, {b})")
    except (PermissionError, FileNotFoundError) as e:
        print(f"Error: {e}"); sys.exit(1)
    try:
        set_keyboard_color(r, g, b)
        print(f"Keyboard -> RGB({r}, {g}, {b})")
    except (PermissionError, FileNotFoundError) as e:
        print(f"Error: {e}"); sys.exit(1)


def cmd_kb(args):
    if len(args) not in (1, 3):
        print("Usage: kb <color>  or  kb <R> <G> <B>"); sys.exit(1)
    r, g, b = parse_rgb(args)
    try:
        set_keyboard_color(r, g, b)
        print(f"Keyboard -> RGB({r}, {g}, {b})")
    except (PermissionError, FileNotFoundError) as e:
        print(f"Error: {e}"); sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    if cmd == "cycle":
        cmd_cycle(args)
    elif cmd == "rgb":
        cmd_rgb(args)
    elif cmd == "elc":
        cmd_elc(args)
    elif cmd == "kb":
        cmd_kb(args)
    else:
        print(f"Unknown command '{cmd}'")
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main()
