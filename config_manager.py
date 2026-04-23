"""
config_manager.py — Load/save JSON config and manage Windows startup registry.
"""

import json
import os
import sys
import winreg

APP_NAME = "PS2GHtoPC"
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# Registry key for Windows startup
STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

# Default key bindings: controller_input_name -> keyboard_key_string
DEFAULT_BINDINGS = {
    "green_fret":  "a",
    "red_fret":    "s",
    "yellow_fret": "d",
    "blue_fret":   "f",
    "orange_fret": "g",
    "strum_up":    "up",
    "strum_down":  "down",
    "whammy":      "w",
    "select":      "space",
    "start":       "enter",
}

# Display-friendly names and colors for UI
INPUT_DISPLAY = {
    "green_fret":  {"label": "Green Fret",   "color": "#00E676"},
    "red_fret":    {"label": "Red Fret",     "color": "#FF1744"},
    "yellow_fret": {"label": "Yellow Fret",  "color": "#FFEA00"},
    "blue_fret":   {"label": "Blue Fret",    "color": "#2979FF"},
    "orange_fret": {"label": "Orange Fret",  "color": "#FF9100"},
    "strum_up":    {"label": "Strum Up",     "color": "#B0BEC5"},
    "strum_down":  {"label": "Strum Down",   "color": "#B0BEC5"},
    "whammy":      {"label": "Whammy Bar",   "color": "#CE93D8"},
    "select":      {"label": "Star Power",   "color": "#FFD740"},
    "start":       {"label": "Start",        "color": "#80CBC4"},
}

# Ordered list for UI display
INPUT_ORDER = [
    "green_fret", "red_fret", "yellow_fret", "blue_fret", "orange_fret",
    "strum_up", "strum_down", "whammy", "select", "start",
]

DEFAULT_CONFIG = {
    "bindings": dict(DEFAULT_BINDINGS),
    # Maps controller_input_name -> {"type": "button"|"axis"|"hat", "index": int, ...}
    "controller_map": {},
    "auto_start": False,
    "start_minimized": False,
    "service_running": True,
    # Whammy deadzone — helps with axis collision issues on cheap adapters
    "whammy_deadzone": 0.3,
    # Whammy axis collision filtering: if True, suppress whammy when another axis is moving
    "whammy_collision_filter": True,
    "preferred_controller_name": "",
}


def load_config() -> dict:
    """Load config from disk, merging with defaults for any missing keys."""
    config = dict(DEFAULT_CONFIG)
    config["bindings"] = dict(DEFAULT_BINDINGS)

    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)

            # Merge saved into defaults
            for key in DEFAULT_CONFIG:
                if key in saved:
                    if key == "bindings":
                        # Merge bindings — keep defaults for any missing keys
                        merged_bindings = dict(DEFAULT_BINDINGS)
                        merged_bindings.update(saved["bindings"])
                        config["bindings"] = merged_bindings
                    else:
                        config[key] = saved[key]
        except (json.JSONDecodeError, IOError):
            pass  # Corrupted config — use defaults

    return config


def save_config(config: dict):
    """Save config to disk."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
    except IOError as e:
        print(f"[config_manager] Error saving config: {e}")


def get_exe_path() -> str:
    """Get the path to the current executable (handles PyInstaller frozen builds)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    else:
        return f'"{sys.executable}" "{os.path.abspath(__file__).replace("config_manager.py", "main.py")}"'


def add_to_startup():
    """Add this app to Windows startup via registry."""
    try:
        exe_path = get_exe_path()
        # Add --minimized flag for startup
        startup_cmd = f'{exe_path} --minimized'

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH,
            0, winreg.KEY_SET_VALUE
        )
        with key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, startup_cmd)
        return True
    except Exception as e:
        print(f"[config_manager] Error adding to startup: {e}")
        return False


def remove_from_startup():
    """Remove this app from Windows startup."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH,
            0, winreg.KEY_SET_VALUE
        )
        with key:
            winreg.DeleteValue(key, APP_NAME)
        return True
    except FileNotFoundError:
        return True  # Already not in startup
    except Exception as e:
        print(f"[config_manager] Error removing from startup: {e}")
        return False


def is_in_startup() -> bool:
    """Check if the app is registered in Windows startup."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH,
            0, winreg.KEY_READ
        )
        with key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except FileNotFoundError:
        return False
    except Exception:
        return False
