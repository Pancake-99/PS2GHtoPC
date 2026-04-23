"""
main.py — Entry point for PS2GHtoPC.

Orchestrates the controller reader, keyboard sender, system tray, and GUI.
Handles the guided detection wizard flow.
"""

import sys
import threading
import time
import os
import logging

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler("ps2ghtopc.log", mode="a", encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("main")

from config_manager import (
    load_config, save_config, INPUT_ORDER, INPUT_DISPLAY,
    DEFAULT_BINDINGS, add_to_startup, remove_from_startup,
)
from keyboard_sender import KeyboardSender
from controller import ControllerReader
from tray import TrayIcon
from ui import AppUI


class PS2GHtoPC:
    """Main application coordinator."""

    def __init__(self, start_minimized: bool = False):
        self._config = load_config()
        self._keyboard = KeyboardSender()
        self._controller = ControllerReader(self._config)
        self._tray = TrayIcon()
        self._ui = None  # Created on main thread

        self._service_running = False
        self._start_minimized = start_minimized or self._config.get("start_minimized", False)

        # Detection wizard state
        self._detection_queue = []   # List of input_names to detect
        self._detection_step = 0
        self._detecting_single = None  # If detecting a single input

    def run(self):
        """Start the application."""
        logger.info("Starting PS2GHtoPC Application...")
        # ── Setup controller callbacks ──
        self._controller.on_input_press = self._on_controller_press
        self._controller.on_input_release = self._on_controller_release
        self._controller.on_raw_event = self._on_raw_event
        self._controller.on_connection_change = self._on_connection_change
        self._controller.on_available_controllers_change = self._on_available_controllers_change
        self._controller.on_axis_value = self._on_axis_value

        # ── Start controller reader ──
        self._controller.start()

        # ── Create and setup UI ──
        self._ui = AppUI()
        self._setup_ui_callbacks()

        # ── Start system tray ──
        self._tray.on_show = self._show_window
        self._tray.on_toggle = self._toggle_service
        self._tray.on_quit = self._quit_app
        self._tray.start()

        # ── Initialize UI state ──
        self._ui.update_bindings_display(
            self._config["bindings"],
            self._config.get("controller_map", {}),
        )
        self._ui.update_settings_display(self._config)
        self._update_tray_state()

        # ── Auto-start service if config says so ──
        if self._config.get("service_running", True):
            self._start_service()

        # ── Start minimized? ──
        if self._start_minimized:
            self._ui.withdraw()
        else:
            self._ui.deiconify()

        # ── Run the tkinter mainloop (blocks) ──
        self._ui.mainloop()

    def _setup_ui_callbacks(self):
        """Wire up UI callbacks."""
        self._ui.on_toggle_service = self._toggle_service
        self._ui.on_start_detection = self._start_detection
        self._ui.on_rebind_key = self._rebind_key
        self._ui.on_reset_binding = self._reset_binding
        self._ui.on_auto_start_change = self._on_auto_start_change
        self._ui.on_start_minimized_change = self._on_start_minimized_change
        self._ui.on_close_to_tray_change = self._on_close_to_tray_change
        self._ui.on_controller_selected = self._on_controller_selected
        self._ui.on_close = self._on_ui_close

    # ═══════════════════════════════════════════════════════════════
    #  SERVICE CONTROL
    # ═══════════════════════════════════════════════════════════════

    def _start_service(self):
        """Start translating controller inputs to keyboard."""
        self._service_running = True
        self._controller.set_service_active(True)
        self._config["service_running"] = True
        save_config(self._config)

        if self._ui:
            self._ui.after(0, lambda: self._ui.update_service_state(True))
        self._update_tray_state()

    def _stop_service(self):
        """Stop translating controller inputs to keyboard."""
        self._service_running = False
        self._controller.set_service_active(False)
        self._keyboard.release_all()
        self._config["service_running"] = False
        save_config(self._config)

        if self._ui:
            self._ui.after(0, lambda: self._ui.update_service_state(False))
        self._update_tray_state()

    def _toggle_service(self):
        """Toggle service on/off."""
        if self._service_running:
            self._stop_service()
        else:
            self._start_service()

    # ═══════════════════════════════════════════════════════════════
    #  CONTROLLER CALLBACKS (called from controller thread)
    # ═══════════════════════════════════════════════════════════════

    def _on_controller_press(self, input_name: str):
        """Called when a mapped controller input is pressed."""
        # Update UI
        if self._ui:
            self._ui.after(0, lambda n=input_name: self._ui.update_input_state(n, True))

        # Send keyboard key if service is active
        if self._service_running:
            key = self._config["bindings"].get(input_name)
            if key:
                self._keyboard.press_key(key)

    def _on_controller_release(self, input_name: str):
        """Called when a mapped controller input is released."""
        # Update UI
        if self._ui:
            self._ui.after(0, lambda n=input_name: self._ui.update_input_state(n, False))

        # Release keyboard key
        if self._service_running:
            key = self._config["bindings"].get(input_name)
            if key:
                self._keyboard.release_key(key)

    def _on_raw_event(self, event_info: dict):
        """Called in detection mode with raw controller events."""
        if not self._detection_queue:
            return

        current_input = self._detection_queue[0]

        # Build mapping entry
        mapping = {
            "type": event_info["type"],
            "index": event_info["index"],
        }

        # For axis inputs, record the direction
        if event_info["type"] == "axis":
            mapping["direction"] = 1 if event_info["value"] > 0 else -1

        # For hat inputs, record the value
        if event_info["type"] == "hat":
            mapping["value"] = list(event_info["value"])

        # Save to config
        self._config.setdefault("controller_map", {})[current_input] = mapping
        save_config(self._config)

        # Advance to next input
        self._detection_queue.pop(0)
        self._detection_step += 1

        if self._detection_queue:
            # Show next step
            next_input = self._detection_queue[0]
            if self._ui:
                self._ui.after(0, lambda: self._ui.show_detection_wizard(
                    next_input, self._detection_step + 1,
                    self._detection_step + len(self._detection_queue)
                ))
        else:
            # Detection complete
            self._controller.set_detection_mode(False)
            if self._ui:
                self._ui.after(0, self._on_detection_complete)

    def _on_connection_change(self, connected: bool, name: str):
        """Called when controller connects/disconnects."""
        logger.info(f"UI update connection change: {connected}, {name}")
        if self._ui:
            self._ui.after(0, lambda: self._ui.update_connection(connected, name))
        self._update_tray_state()

    def _on_available_controllers_change(self, controllers: list):
        """Called when the list of available controllers changes."""
        logger.info(f"UI update available controllers: {controllers}")
        preferred = self._config.get("preferred_controller_name", "")
        if self._ui:
            self._ui.after(0, lambda: self._ui.update_controller_list(controllers, preferred))

    def _on_controller_selected(self, display_name: str):
        """Called when the user selects a controller from the UI dropdown."""
        logger.info(f"User selected controller: {display_name}")
        # Find the controller dict by display name
        for c in self._controller.available_controllers:
            if c["display"] == display_name:
                self._controller.set_preferred_controller(c["display"])
                # The config gets saved internally by controller reader, but we can sync here
                self._config["preferred_controller_name"] = c["display"]
                save_config(self._config)
                break

    def _on_axis_value(self, input_name: str, value: float):
        """Called for live axis value updates (for monitoring)."""
        pass  # Could be used for live whammy visualization

    # ═══════════════════════════════════════════════════════════════
    #  DETECTION WIZARD
    # ═══════════════════════════════════════════════════════════════

    def _start_detection(self, single_input: str | None):
        """Start the guided detection wizard."""
        if not self._controller.connected:
            return

        # Pause service during detection
        was_running = self._service_running
        if was_running:
            self._stop_service()

        if single_input:
            # Detect a single input
            self._detection_queue = [single_input]
        else:
            # Detect all inputs in order
            self._detection_queue = list(INPUT_ORDER)

        self._detection_step = 0
        self._controller.set_detection_mode(True)

        # Show first step in UI
        first_input = self._detection_queue[0]
        if self._ui:
            self._ui.after(0, lambda: self._ui.show_detection_wizard(
                first_input, 1, len(self._detection_queue)
            ))

    def _on_detection_complete(self):
        """Called when detection wizard finishes."""
        self._ui.end_detection_display()
        self._ui.update_bindings_display(
            self._config["bindings"],
            self._config.get("controller_map", {}),
        )

    # ═══════════════════════════════════════════════════════════════
    #  KEY REBINDING
    # ═══════════════════════════════════════════════════════════════

    def _rebind_key(self, input_name: str, new_key: str):
        """Rebind a keyboard key for a controller input."""
        self._config["bindings"][input_name] = new_key
        save_config(self._config)

        if self._ui:
            self._ui.update_bindings_display(
                self._config["bindings"],
                self._config.get("controller_map", {}),
            )

    def _reset_binding(self, input_name: str):
        """Reset a binding to default."""
        default_key = DEFAULT_BINDINGS.get(input_name)
        if default_key:
            self._config["bindings"][input_name] = default_key
            save_config(self._config)

            if self._ui:
                self._ui.update_bindings_display(
                    self._config["bindings"],
                    self._config.get("controller_map", {}),
                )

    # ═══════════════════════════════════════════════════════════════
    #  SETTINGS
    # ═══════════════════════════════════════════════════════════════

    def _on_auto_start_change(self, enabled: bool):
        """Toggle Windows startup."""
        self._config["auto_start"] = enabled
        if enabled:
            add_to_startup()
        else:
            remove_from_startup()
        save_config(self._config)

    def _on_start_minimized_change(self, enabled: bool):
        """Toggle start minimized."""
        self._config["start_minimized"] = enabled
        save_config(self._config)

    def _on_close_to_tray_change(self, enabled: bool):
        """Toggle close to tray."""
        self._config["close_to_tray"] = enabled
        save_config(self._config)

    # ═══════════════════════════════════════════════════════════════
    #  WINDOW / TRAY MANAGEMENT
    # ═══════════════════════════════════════════════════════════════

    def _show_window(self):
        """Show the main window (from tray)."""
        if self._ui:
            self._ui.after(0, self._ui.deiconify)
            self._ui.after(10, self._ui.lift)
            self._ui.after(20, self._ui.focus_force)

    def _on_ui_close(self):
        """Handle window close."""
        # Save whammy settings before hiding
        if self._ui:
            whammy = self._ui.get_whammy_settings()
            self._config["whammy_deadzone"] = whammy["whammy_deadzone"]
            self._config["whammy_collision_filter"] = whammy["whammy_collision_filter"]
            # Update controller config reference
            self._controller.config = self._config
            save_config(self._config)

        if self._config.get("close_to_tray", False):
            logger.info("Closing to tray...")
            self._ui.withdraw()
        else:
            logger.info("Quitting completely...")
            self._quit_app()

    def _quit_app(self):
        """Fully quit the application."""
        logger.info("Quitting PS2GHtoPC...")
        # Save final state
        if self._ui:
            try:
                whammy = self._ui.get_whammy_settings()
                self._config["whammy_deadzone"] = whammy["whammy_deadzone"]
                self._config["whammy_collision_filter"] = whammy["whammy_collision_filter"]
            except Exception:
                pass

        save_config(self._config)

        # Cleanup
        self._keyboard.release_all()
        self._controller.stop()
        self._tray.stop()

        if self._ui:
            self._ui.after(0, self._ui.destroy)

    def _update_tray_state(self):
        """Update tray icon based on current state."""
        self._tray.update_state(
            self._service_running,
            self._controller.connected,
        )


def main():
    start_minimized = "--minimized" in sys.argv
    app = PS2GHtoPC(start_minimized=start_minimized)
    app.run()


if __name__ == "__main__":
    main()
