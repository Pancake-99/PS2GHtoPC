"""
controller.py — Pygame joystick reader with detection mode and whammy collision filtering.

Runs in a background thread, reading PS2 Guitar Hero controller inputs via
a PS2-to-USB adapter. Supports two modes:
  - Detection mode: Reports raw button/axis/hat events for guided mapping.
  - Normal mode: Translates mapped controller inputs to keyboard keys.

Known issue handled: Many cheap PS2-to-USB adapters share the whammy bar axis
with the tilt sensor or strum bar. We mitigate this with:
  - Configurable deadzone for whammy axis
  - Collision filtering to suppress phantom axis movements
  - Option to disable whammy entirely
"""

import threading
import time
import pygame
import logging

logger = logging.getLogger("controller")


class ControllerReader:
    """Reads joystick inputs from a PS2 Guitar Hero controller via USB adapter."""

    def __init__(self, config: dict):
        self.config = config
        self._joystick = None
        self._running = False
        self._thread = None
        self._service_active = False

        # Callbacks
        self.on_input_press = None    # (input_name: str) -> called when mapped input is pressed
        self.on_input_release = None  # (input_name: str) -> called when mapped input is released
        self.on_raw_event = None      # (event_info: dict) -> called in detection mode
        self.on_connection_change = None  # (connected: bool, name: str) -> called on connect/disconnect
        self.on_available_controllers_change = None # (controllers: list) -> called when device list changes
        self.on_axis_value = None     # (input_name: str, value: float) -> for live axis monitoring

        # State tracking
        self.connected = False
        self.controller_name = ""
        self.available_controllers = [] # List of dicts with 'id' and 'name'
        self._preferred_name = self.config.get("preferred_controller_name", "")
        self._detection_mode = False
        self._button_states = {}  # Track button press states
        self._hat_states = {}     # Track hat (d-pad) states
        self._axis_states = {}    # Track axis states
        self._last_axis_times = {}  # For collision filtering

    def start(self):
        """Start the controller reader thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the controller reader thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def set_service_active(self, active: bool):
        """Enable/disable keyboard output (keeps reading inputs for UI)."""
        self._service_active = active

    def set_detection_mode(self, enabled: bool):
        """Enable/disable detection mode (reports raw events)."""
        self._detection_mode = enabled

    def set_preferred_controller(self, name: str):
        """Set the preferred controller name and attempt to reconnect."""
        logger.info(f"Setting preferred controller to: {name}")
        self._preferred_name = name
        self.config["preferred_controller_name"] = name
        # Disconnect current to force reconnect in the loop
        if self._joystick:
            logger.debug("Quitting current joystick to switch preferred")
            self._joystick.quit()
        self.connected = False
        self._joystick = None

    def _init_pygame(self):
        """Initialize pygame joystick subsystem."""
        pygame.init()
        pygame.joystick.init()

    def _update_available_controllers(self) -> bool:
        """Update the list of available controllers. Returns True if changed."""
        count = pygame.joystick.get_count()
        new_list = []
        for i in range(count):
            try:
                temp_joy = pygame.joystick.Joystick(i)
                name = temp_joy.get_name()
                # Use a unique string so the UI can distinguish identical names
                display_name = f"{name} ({i})"
                new_list.append({"id": i, "name": name, "display": display_name})
            except Exception:
                pass

        changed = False
        if len(new_list) != len(self.available_controllers):
            changed = True
        else:
            for a, b in zip(new_list, self.available_controllers):
                if a["display"] != b["display"]:
                    changed = True
                    break

        if changed:
            logger.info(f"Available controllers changed: {new_list}")
            self.available_controllers = new_list
            if self.on_available_controllers_change:
                self.on_available_controllers_change(new_list)
        
        return changed

    def _try_connect(self) -> bool:
        """Attempt to connect to a joystick, prioritizing preferred name."""
        try:
            self._update_available_controllers()
            
            count = pygame.joystick.get_count()
            if count == 0:
                if self.connected:
                    self.connected = False
                    self.controller_name = ""
                    if self.on_connection_change:
                        self.on_connection_change(False, "")
                return False

            target_index = 0
            if self._preferred_name:
                for c in self.available_controllers:
                    if c["display"] == self._preferred_name or c["name"] == self._preferred_name:
                        target_index = c["id"]
                        break

            self._joystick = pygame.joystick.Joystick(target_index)
            self._joystick.init()
            self.connected = True
            self.controller_name = self._joystick.get_name()
            self._button_states = {}
            self._hat_states = {}
            self._axis_states = {}
            
            logger.info(f"Connected to joystick '{self.controller_name}' (Index: {target_index})")
            if self.on_connection_change:
                self.on_connection_change(True, self.controller_name)
            return True

        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    def _run_loop(self):
        """Main polling loop — runs in background thread."""
        self._init_pygame()
        reconnect_timer = 0

        while self._running:
            # Try to connect if not connected
            if not self.connected:
                reconnect_timer += 1
                if reconnect_timer >= 30:  # Try every ~1.5 seconds
                    reconnect_timer = 0
                    self._try_connect()
                time.sleep(0.05)
                # Pump events even when disconnected to avoid event queue buildup
                try:
                    pygame.event.pump()
                except Exception:
                    pass
                continue

            # Process events
            try:
                for event in pygame.event.get():
                    if event.type == pygame.JOYDEVICEADDED or event.type == pygame.JOYDEVICEREMOVED:
                        logger.debug(f"Event {pygame.event.event_name(event.type)} received")
                        self._update_available_controllers()
                        
                        if event.type == pygame.JOYDEVICEREMOVED:
                            logger.info("A joystick was removed. Triggering safe disconnect.")
                            # Safely disconnect and let the loop reconnect the preferred one
                            self.connected = False
                            self.controller_name = ""
                            if self._joystick:
                                self._joystick.quit()
                                self._joystick = None
                            if self.on_connection_change:
                                self.on_connection_change(False, "")
                                
                        if not self.connected:
                            logger.debug("Attempting to connect after event.")
                            self._try_connect()
                        continue

                    if self._detection_mode:
                        self._handle_detection_event(event)
                    else:
                        self._handle_normal_event(event)

            except pygame.error as e:
                # Joystick disconnected
                logger.error(f"Pygame error in event loop: {e}")
                self.connected = False
                self.controller_name = ""
                self._joystick = None
                if self.on_connection_change:
                    self.on_connection_change(False, "")

            time.sleep(0.008)  # ~120Hz polling

        # Cleanup
        logger.info("Shutting down controller reader loop")
        try:
            pygame.joystick.quit()
            pygame.quit()
        except Exception:
            pass

    def _handle_detection_event(self, event):
        """In detection mode, report raw events back to the UI."""
        info = None

        if event.type == pygame.JOYBUTTONDOWN:
            info = {
                "type": "button",
                "index": event.button,
                "value": 1,
                "display": f"Button {event.button}",
            }
        elif event.type == pygame.JOYBUTTONUP:
            # Don't report button releases in detection mode
            pass
        elif event.type == pygame.JOYAXISMOTION:
            # Only report significant axis movements
            if abs(event.value) > 0.4:
                info = {
                    "type": "axis",
                    "index": event.axis,
                    "value": round(event.value, 2),
                    "display": f"Axis {event.axis} ({event.value:+.2f})",
                }
        elif event.type == pygame.JOYHATMOTION:
            if event.value != (0, 0):
                info = {
                    "type": "hat",
                    "index": event.hat,
                    "value": event.value,
                    "display": f"Hat {event.hat} {event.value}",
                }

        if info and self.on_raw_event:
            self.on_raw_event(info)

    def _handle_normal_event(self, event):
        """In normal mode, translate mapped inputs to callbacks."""
        controller_map = self.config.get("controller_map", {})
        if not controller_map:
            return

        if event.type == pygame.JOYBUTTONDOWN:
            input_name = self._find_mapped_input("button", event.button)
            if input_name:
                self._fire_press(input_name)

        elif event.type == pygame.JOYBUTTONUP:
            input_name = self._find_mapped_input("button", event.button)
            if input_name:
                self._fire_release(input_name)

        elif event.type == pygame.JOYAXISMOTION:
            self._handle_axis(event.axis, event.value)

        elif event.type == pygame.JOYHATMOTION:
            self._handle_hat(event.hat, event.value)

    def _handle_axis(self, axis_index: int, value: float):
        """Handle axis events with deadzone and collision filtering."""
        controller_map = self.config.get("controller_map", {})
        now = time.time()

        # Find all inputs mapped to this axis
        for input_name, mapping in controller_map.items():
            if mapping.get("type") != "axis" or mapping.get("index") != axis_index:
                continue

            # Whammy collision filtering
            if input_name == "whammy":
                deadzone = self.config.get("whammy_deadzone", 0.3)
                collision_filter = self.config.get("whammy_collision_filter", True)

                # Report raw axis value for UI monitoring
                if self.on_axis_value:
                    self.on_axis_value(input_name, value)

                if collision_filter:
                    # Check if another axis moved very recently (collision)
                    for other_axis, last_time in self._last_axis_times.items():
                        if other_axis != axis_index and (now - last_time) < 0.05:
                            return  # Suppress — likely a collision

                # Apply deadzone
                expected_dir = mapping.get("direction", 1)
                adjusted = value * expected_dir
                was_active = self._axis_states.get((axis_index, input_name), False)

                if adjusted > deadzone and not was_active:
                    self._axis_states[(axis_index, input_name)] = True
                    self._fire_press(input_name)
                elif adjusted <= deadzone * 0.5 and was_active:
                    self._axis_states[(axis_index, input_name)] = False
                    self._fire_release(input_name)

            else:
                # Non-whammy axis input (e.g., strum on some adapters)
                threshold = 0.5
                expected_dir = mapping.get("direction", 1)
                adjusted = value * expected_dir
                was_active = self._axis_states.get((axis_index, input_name), False)

                if adjusted > threshold and not was_active:
                    self._axis_states[(axis_index, input_name)] = True
                    self._fire_press(input_name)
                elif adjusted <= threshold * 0.5 and was_active:
                    self._axis_states[(axis_index, input_name)] = False
                    self._fire_release(input_name)

                # Report axis value for UI
                if self.on_axis_value:
                    self.on_axis_value(input_name, value)

        # Track axis activity times for collision filtering
        self._last_axis_times[axis_index] = now

    def _handle_hat(self, hat_index: int, value: tuple):
        """Handle hat/d-pad events (used by strum bar on many adapters)."""
        controller_map = self.config.get("controller_map", {})

        for input_name, mapping in controller_map.items():
            if mapping.get("type") != "hat" or mapping.get("index") != hat_index:
                continue

            expected_value = tuple(mapping.get("value", [0, 0]))
            was_active = self._hat_states.get(input_name, False)

            if value == expected_value and not was_active:
                self._hat_states[input_name] = True
                self._fire_press(input_name)
            elif value != expected_value and was_active:
                self._hat_states[input_name] = False
                self._fire_release(input_name)

    def _find_mapped_input(self, event_type: str, index: int) -> str | None:
        """Find which input name is mapped to a given button/axis/hat index."""
        controller_map = self.config.get("controller_map", {})
        for input_name, mapping in controller_map.items():
            if mapping.get("type") == event_type and mapping.get("index") == index:
                return input_name
        return None

    def _fire_press(self, input_name: str):
        """Fire press callback."""
        if self.on_input_press:
            self.on_input_press(input_name)

    def _fire_release(self, input_name: str):
        """Fire release callback."""
        if self.on_input_release:
            self.on_input_release(input_name)

    def get_info(self) -> dict:
        """Get current controller info for the UI."""
        info = {
            "connected": self.connected,
            "name": self.controller_name,
            "num_buttons": 0,
            "num_axes": 0,
            "num_hats": 0,
        }
        if self._joystick and self.connected:
            try:
                info["num_buttons"] = self._joystick.get_numbuttons()
                info["num_axes"] = self._joystick.get_numaxes()
                info["num_hats"] = self._joystick.get_numhats()
            except Exception:
                pass
        return info
