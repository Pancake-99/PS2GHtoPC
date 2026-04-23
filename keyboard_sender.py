"""
keyboard_sender.py — Send keyboard press/release events using pynput.
"""

from pynput.keyboard import Key, Controller, KeyCode

# Map of string key names to pynput Key objects
SPECIAL_KEYS = {
    "up":        Key.up,
    "down":      Key.down,
    "left":      Key.left,
    "right":     Key.right,
    "space":     Key.space,
    "enter":     Key.enter,
    "tab":       Key.tab,
    "escape":    Key.esc,
    "esc":       Key.esc,
    "backspace": Key.backspace,
    "delete":    Key.delete,
    "shift":     Key.shift,
    "ctrl":      Key.ctrl,
    "alt":       Key.alt,
    "capslock":  Key.caps_lock,
    "f1":  Key.f1,
    "f2":  Key.f2,
    "f3":  Key.f3,
    "f4":  Key.f4,
    "f5":  Key.f5,
    "f6":  Key.f6,
    "f7":  Key.f7,
    "f8":  Key.f8,
    "f9":  Key.f9,
    "f10": Key.f10,
    "f11": Key.f11,
    "f12": Key.f12,
    "home":      Key.home,
    "end":       Key.end,
    "pageup":    Key.page_up,
    "pagedown":  Key.page_down,
    "insert":    Key.insert,
    "numlock":   Key.num_lock,
    "printscreen": Key.print_screen,
    "scrolllock": Key.scroll_lock,
    "pause":     Key.pause,
}

# Reverse mapping for display
KEY_DISPLAY_NAMES = {
    "up": "↑", "down": "↓", "left": "←", "right": "→",
    "space": "Space", "enter": "Enter", "tab": "Tab",
    "escape": "Esc", "esc": "Esc", "backspace": "Backspace",
    "delete": "Delete", "shift": "Shift", "ctrl": "Ctrl", "alt": "Alt",
}


class KeyboardSender:
    """Translates string key names to pynput key events."""

    def __init__(self):
        self._controller = Controller()
        self._pressed_keys = set()  # Track currently pressed keys to avoid repeats

    def _resolve_key(self, key_string: str):
        """Convert a string key name to a pynput key object."""
        key_lower = key_string.lower().strip()
        if key_lower in SPECIAL_KEYS:
            return SPECIAL_KEYS[key_lower]
        elif len(key_lower) == 1:
            return KeyCode.from_char(key_lower)
        else:
            # Try as a character anyway
            return KeyCode.from_char(key_string[0])

    def press_key(self, key_string: str):
        """Press a key down (if not already pressed)."""
        if key_string in self._pressed_keys:
            return
        try:
            key = self._resolve_key(key_string)
            self._controller.press(key)
            self._pressed_keys.add(key_string)
        except Exception as e:
            print(f"[keyboard_sender] Error pressing '{key_string}': {e}")

    def release_key(self, key_string: str):
        """Release a key."""
        if key_string not in self._pressed_keys:
            return
        try:
            key = self._resolve_key(key_string)
            self._controller.release(key)
            self._pressed_keys.discard(key_string)
        except Exception as e:
            print(f"[keyboard_sender] Error releasing '{key_string}': {e}")

    def release_all(self):
        """Release all currently pressed keys."""
        for key_string in list(self._pressed_keys):
            self.release_key(key_string)

    @staticmethod
    def get_display_name(key_string: str) -> str:
        """Get a user-friendly display name for a key."""
        key_lower = key_string.lower().strip()
        if key_lower in KEY_DISPLAY_NAMES:
            return KEY_DISPLAY_NAMES[key_lower]
        return key_string.upper() if len(key_string) == 1 else key_string.capitalize()

    @staticmethod
    def get_all_bindable_keys() -> list:
        """Return a list of all bindable key strings."""
        keys = []
        # Letters
        for c in "abcdefghijklmnopqrstuvwxyz":
            keys.append(c)
        # Numbers
        for c in "0123456789":
            keys.append(c)
        # Special keys
        keys.extend(sorted(SPECIAL_KEYS.keys()))
        return keys
