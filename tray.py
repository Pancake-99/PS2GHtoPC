"""
tray.py — System tray integration using pystray.
"""

import threading
import pystray
from PIL import Image, ImageDraw, ImageFont


def _create_icon_image(color: str = "#00E676") -> Image.Image:
    """Create a simple guitar-pick shaped tray icon."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Parse hex color
    r = int(color[1:3], 16)
    g = int(color[3:5], 16)
    b = int(color[5:7], 16)

    # Draw a rounded circle (guitar pick shape simplified)
    draw.ellipse([8, 4, 56, 52], fill=(r, g, b, 255))
    # Small triangle at bottom for pick point
    draw.polygon([(22, 46), (42, 46), (32, 62)], fill=(r, g, b, 255))

    # Draw "GH" text
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except (OSError, IOError):
        font = ImageFont.load_default()

    draw.text((17, 14), "GH", fill=(255, 255, 255, 255), font=font)

    return img


class TrayIcon:
    """System tray icon with context menu."""

    # Icon color states
    COLOR_ACTIVE = "#00E676"     # Green — service running, controller connected
    COLOR_STOPPED = "#78909C"    # Gray — service stopped
    COLOR_NO_CTRL = "#FF5252"    # Red — no controller detected

    def __init__(self):
        self._icon = None
        self._thread = None

        # Callbacks set by main.py
        self.on_show = None       # Called when user clicks "Show App"
        self.on_toggle = None     # Called when user clicks "Start/Stop"
        self.on_quit = None       # Called when user clicks "Quit"

        self._service_running = True
        self._controller_connected = False

    def start(self):
        """Start the tray icon in a background thread."""
        if self._thread and self._thread.is_alive():
            return

        menu = pystray.Menu(
            pystray.MenuItem("Show PS2GHtoPC", self._on_show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda item: "⏹ Stop Service" if self._service_running else "▶ Start Service",
                self._on_toggle,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._on_quit),
        )

        color = self._get_color()
        image = _create_icon_image(color)
        self._icon = pystray.Icon("PS2GHtoPC", image, "PS2GHtoPC", menu)

        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the tray icon."""
        if self._icon:
            try:
                self._icon.stop()
            except Exception:
                pass

    def update_state(self, service_running: bool, controller_connected: bool):
        """Update the tray icon color based on current state."""
        self._service_running = service_running
        self._controller_connected = controller_connected

        color = self._get_color()
        if self._icon:
            try:
                self._icon.icon = _create_icon_image(color)

                # Update tooltip
                if not controller_connected:
                    self._icon.title = "PS2GHtoPC — No Controller"
                elif not service_running:
                    self._icon.title = "PS2GHtoPC — Stopped"
                else:
                    self._icon.title = "PS2GHtoPC — Active"
            except Exception:
                pass

    def _get_color(self) -> str:
        if not self._controller_connected:
            return self.COLOR_NO_CTRL
        if not self._service_running:
            return self.COLOR_STOPPED
        return self.COLOR_ACTIVE

    def _on_show(self, icon, item):
        if self.on_show:
            self.on_show()

    def _on_toggle(self, icon, item):
        if self.on_toggle:
            self.on_toggle()

    def _on_quit(self, icon, item):
        if self.on_quit:
            self.on_quit()
