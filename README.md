Totally vibe coded. Just throwing it up so other people can RGB on Alienware M16 R1 with linux. Requires sudo unless you set udev rules for stuff like:

SUBSYSTEM=="hidraw", ATTRS{idVendor}=="187c", ATTRS{idProduct}=="0551", GROUP="users", MODE="0660"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0d62", ATTRS{idProduct}=="d2b0", GROUP="users", MODE="0660"


```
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
```
