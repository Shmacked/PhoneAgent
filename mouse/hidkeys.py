"""US HID keyboard strokes for the Bluetooth keyboard reports.

Each stroke is (modifier, usage). Modifier bit 0 is left Control, bit 1 is
left Shift, bit 2 is left Option, bit 3 is left Command. The phone's hardware
keyboard layout has to be US for the characters to match.
"""
from __future__ import annotations

# usage ids from the USB HID keyboard page
_PLAIN = {
    "a": 0x04, "b": 0x05, "c": 0x06, "d": 0x07, "e": 0x08, "f": 0x09,
    "g": 0x0A, "h": 0x0B, "i": 0x0C, "j": 0x0D, "k": 0x0E, "l": 0x0F,
    "m": 0x10, "n": 0x11, "o": 0x12, "p": 0x13, "q": 0x14, "r": 0x15,
    "s": 0x16, "t": 0x17, "u": 0x18, "v": 0x19, "w": 0x1A, "x": 0x1B,
    "y": 0x1C, "z": 0x1D,
    "1": 0x1E, "2": 0x1F, "3": 0x20, "4": 0x21, "5": 0x22,
    "6": 0x23, "7": 0x24, "8": 0x25, "9": 0x26, "0": 0x27,
    "\n": 0x28, "\r": 0x28, "\t": 0x2B, " ": 0x2C,
    "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31,
    ";": 0x33, "'": 0x34, "`": 0x35, ",": 0x36, ".": 0x37, "/": 0x38,
}
_SHIFT = {
    "A": 0x04, "B": 0x05, "C": 0x06, "D": 0x07, "E": 0x08, "F": 0x09,
    "G": 0x0A, "H": 0x0B, "I": 0x0C, "J": 0x0D, "K": 0x0E, "L": 0x0F,
    "M": 0x10, "N": 0x11, "O": 0x12, "P": 0x13, "Q": 0x14, "R": 0x15,
    "S": 0x16, "T": 0x17, "U": 0x18, "V": 0x19, "W": 0x1A, "X": 0x1B,
    "Y": 0x1C, "Z": 0x1D,
    "!": 0x1E, "@": 0x1F, "#": 0x20, "$": 0x21, "%": 0x22,
    "^": 0x23, "&": 0x24, "*": 0x25, "(": 0x26, ")": 0x27,
    "_": 0x2D, "+": 0x2E, "{": 0x2F, "}": 0x30, "|": 0x31,
    ":": 0x33, '"': 0x34, "~": 0x35, "<": 0x36, ">": 0x37, "?": 0x38,
}
NAMED = {
    "enter": (0, 0x28),
    "return": (0, 0x28),
    "escape": (0, 0x29),
    "esc": (0, 0x29),
    "backspace": (0, 0x2A),
    "tab": (0, 0x2B),
    "space": (0, 0x2C),
    "delete": (0, 0x4C),
    "right": (0, 0x4F),
    "left": (0, 0x50),
    "down": (0, 0x51),
    "up": (0, 0x52),
    "minus": (0, 0x2D),
    "plus": (0x02, 0x2E),
    "equal": (0, 0x2E),
}
ALIASES = {
    "home": "command-h",
    "leave": "command-h",
    "spotlight": "command-space",
    "search": "command-space",
    "switcher": "command-tab",
    "app-switcher": "command-tab",
    "copy": "command-c",
    "paste": "command-v",
    "cut": "command-x",
    "undo": "command-z",
    "redo": "command-shift-z",
    "select-all": "command-a",
    "selectall": "command-a",
    "find": "command-f",
    "reload": "command-r",
    "new-tab": "command-t",
    "close-tab": "command-w",
    "address": "command-l",
    "location": "command-l",
    "screenshot": "command-shift-3",
}
MODS = {
    "ctrl": 0x01,
    "control": 0x01,
    "shift": 0x02,
    "alt": 0x04,
    "option": 0x04,
    "opt": 0x04,
    "command": 0x08,
    "cmd": 0x08,
}

SHIFT = 0x02
COMMAND = 0x08
MAX_TEXT = 500
SHORTCUTS = tuple(sorted(ALIASES))


def stroke_for(char: str) -> tuple[int, int]:
    if char in _PLAIN:
        return 0, _PLAIN[char]
    if char in _SHIFT:
        return SHIFT, _SHIFT[char]
    raise ValueError(f"no US keyboard key for {char!r}")


def strokes_for(text: str) -> list[tuple[int, int]]:
    if len(text) > MAX_TEXT:
        raise ValueError(f"text is longer than {MAX_TEXT} characters")
    return [stroke_for(char) for char in text]


def named_stroke(name: str) -> tuple[int, int]:
    raw = (name or "").strip()
    if not raw:
        raise ValueError("unknown key ''")
    if len(raw) == 1:
        return stroke_for(raw)
    key = raw.lower().replace("+", "-").replace(" ", "-")
    while "--" in key:
        key = key.replace("--", "-")
    key = ALIASES.get(key, key)
    parts = [part for part in key.split("-") if part]
    modifier = 0
    while parts and parts[0] in MODS:
        modifier |= MODS[parts.pop(0)]
    if not parts:
        raise ValueError(f"unknown key {name!r}")
    rest = "-".join(parts)
    if rest in NAMED:
        named_mod, usage = NAMED[rest]
        return modifier | named_mod, usage
    if len(rest) == 1:
        char_mod, usage = stroke_for(rest)
        return modifier | char_mod, usage
    raise ValueError(f"unknown key {name!r}")
