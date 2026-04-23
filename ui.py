"""
ui.py — CustomTkinter GUI for PS2GHtoPC (Widescreen).

Features:
  - Dark premium theme with Guitar Hero fret colors
  - Widescreen split-pane layout with Tabview for dense configuration
  - Status card showing controller connection and service state
  - Live input monitor with animated fret indicators
  - Key bindings table with detect/rebind/reset
  - Guided controller detection wizard
  - Settings toggles for auto-start and start-minimized
  - Controller device selection dropdown
"""

import customtkinter as ctk
import tkinter as tk
from config_manager import INPUT_DISPLAY, INPUT_ORDER, DEFAULT_BINDINGS
from keyboard_sender import KeyboardSender


# ─── Theme constants ────────────────────────────────────────────────
BG_DARK      = "#110617"  # Deep dark purple
BG_CARD      = "#210A30"  # Dark magenta-purple
BG_CARD_ALT  = "#36104C"  # Lighter purple
BORDER_COLOR = "#00E5FF"  # Neon Cyan borders
TEXT_PRIMARY  = "#FFFFFF" # White text
TEXT_SECONDARY = "#00E5FF" # Cyan text
TEXT_DIM      = "#FF007F" # Hot pink text
ACCENT_GREEN  = "#00E5FF" # Cyan instead of green for "Active"
ACCENT_RED    = "#FF007F" # Hot pink instead of red for "Stop"
ACCENT_AMBER  = "#FAFF00" # Neon yellow

FRET_COLORS = {
    "green_fret":  "#00FF41",
    "red_fret":    "#FF003C",
    "yellow_fret": "#FAFF00",
    "blue_fret":   "#00E5FF",
    "orange_fret": "#FF8A00",
}

FONT_FAMILY = "Segoe UI Black"  # Punchy, wide 80s header font
FONT_FAMILY_UI = "Consolas" # Monospaced techy font


# ─── Main Application Window ────────────────────────────────────────
class AppUI(ctk.CTk):
    """Main application window."""

    def __init__(self):
        super().__init__()

        # ── Window setup ──
        self.title("PS2GHtoPC")
        self.geometry("850x550")
        self.minsize(800, 500)
        self.configure(fg_color=BG_DARK)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        try:
            import os
            icon_path = os.path.join(os.path.dirname(__file__), "assets", "icon.ico")
            if os.path.exists(icon_path):
                self.iconbitmap(icon_path)
        except Exception:
            pass

        # ── Callbacks (set by main.py) ──
        self.on_toggle_service = None
        self.on_start_detection = None
        self.on_rebind_key = None       # (input_name, new_key)
        self.on_reset_binding = None    # (input_name)
        self.on_auto_start_change = None
        self.on_start_minimized_change = None
        self.on_close_to_tray_change = None
        self.on_controller_selected = None # (display_name)
        self.on_close = None

        # ── State ──
        self._service_running = False
        self._controller_connected = False
        self._controller_name = ""
        self._active_inputs = set()
        self._detection_active = False
        self._detecting_key_for = None
        
        # ── Main Layout (Widescreen Split) ──
        # Left Panel (Fixed info: Status, Monitor)
        self._left_panel = ctk.CTkFrame(self, fg_color=BG_DARK, corner_radius=0, width=320)
        self._left_panel.pack(side="left", fill="y", padx=16, pady=16)
        self._left_panel.pack_propagate(False)
        
        # Right Panel (Tabs for Bindings, Settings)
        self._right_panel = ctk.CTkFrame(self, fg_color=BG_DARK, corner_radius=0)
        self._right_panel.pack(side="right", fill="both", expand=True, padx=(0, 16), pady=16)

        # ── Build UI Components ──
        self._build_left_panel()
        self._build_right_panel()

        # ── Window close → hide ──
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Key>", self._on_key_press)

    # ═══════════════════════════════════════════════════════════════
    #  LEFT PANEL (Status, Service, Monitor)
    # ═══════════════════════════════════════════════════════════════

    def _build_left_panel(self):
        # Header
        header = ctk.CTkFrame(self._left_panel, fg_color=BG_DARK, corner_radius=0, height=40)
        header.pack(fill="x", pady=(0, 10))
        title = ctk.CTkLabel(
            header, text="PS2GH // TERMINAL",
            font=(FONT_FAMILY, 24, "italic"), text_color=TEXT_PRIMARY,
        )
        title.pack(side="left")

        # Controller Selection
        sel_label = ctk.CTkLabel(self._left_panel, text="ACTIVE CONTROLLER",
                                  font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_DIM)
        sel_label.pack(anchor="w", padx=4, pady=(0, 4))
        
        self._ctrl_dropdown = ctk.CTkOptionMenu(
            self._left_panel, values=["Searching..."], corner_radius=6,
            font=(FONT_FAMILY_UI, 13, "bold"), fg_color=BG_CARD, text_color=TEXT_PRIMARY,
            button_color=ACCENT_RED, button_hover_color="#D10068",
            dropdown_fg_color=BG_CARD, dropdown_hover_color=BG_CARD_ALT, dropdown_text_color=TEXT_PRIMARY,
            command=self._on_ctrl_dropdown_change
        )
        self._ctrl_dropdown.pack(fill="x", padx=4, pady=(0, 16))

        # Status Card
        card = ctk.CTkFrame(self._left_panel, fg_color=BG_CARD, corner_radius=6, 
                            border_width=2, border_color=BORDER_COLOR)
        card.pack(fill="x", pady=(0, 16))

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=14)

        # Connection row
        ctrl_row = ctk.CTkFrame(inner, fg_color="transparent")
        ctrl_row.pack(fill="x")
        self._ctrl_dot = ctk.CTkLabel(ctrl_row, text="■", font=(FONT_FAMILY_UI, 16),
                                       text_color=ACCENT_RED, width=20)
        self._ctrl_dot.pack(side="left")
        self._ctrl_label = ctk.CTkLabel(
            ctrl_row, text="DISCONNECTED",
            font=(FONT_FAMILY_UI, 12, "bold", "italic"), text_color=TEXT_PRIMARY,
        )
        self._ctrl_label.pack(side="left", padx=(6, 0))

        # Service row
        svc_row = ctk.CTkFrame(inner, fg_color="transparent")
        svc_row.pack(fill="x", pady=(10, 0))
        svc_label = ctk.CTkLabel(svc_row, text="SERVICE:",
                                  font=(FONT_FAMILY_UI, 13, "bold"), text_color=TEXT_SECONDARY)
        svc_label.pack(side="left")
        self._svc_status = ctk.CTkLabel(
            svc_row, text="■ STOPPED",
            font=(FONT_FAMILY_UI, 13, "bold", "italic"), text_color=ACCENT_RED,
        )
        self._svc_status.pack(side="left", padx=(6, 0))

        # Start/Stop Button
        self._service_btn = ctk.CTkButton(
            self._left_panel, text="▶ START SYS", height=45,
            font=(FONT_FAMILY, 16, "italic"), corner_radius=6,
            border_width=2, border_color=ACCENT_GREEN,
            fg_color="transparent", hover_color=BG_CARD_ALT,
            text_color=ACCENT_GREEN,
            command=self._toggle_service,
        )
        self._service_btn.pack(fill="x", padx=4, pady=(0, 24))

        # Input Monitor
        mon_label = ctk.CTkLabel(self._left_panel, text="LIVE TELEMETRY",
                                  font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_DIM)
        mon_label.pack(anchor="w", padx=4, pady=(0, 4))
        
        mon_card = ctk.CTkFrame(self._left_panel, fg_color=BG_CARD, corner_radius=6, 
                                border_width=2, border_color=BORDER_COLOR, height=120)
        mon_card.pack(fill="x")
        mon_card.pack_propagate(False)

        self._monitor_canvas = tk.Canvas(
            mon_card, bg=BG_CARD, highlightthickness=0, height=100,
        )
        self._monitor_canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self._monitor_canvas.bind("<Configure>", self._draw_monitor)
        
        self._fret_items = {}
        self._strum_item = None
        self._whammy_item = None

    def _draw_monitor(self, event=None):
        """Draw the guitar neck visualization."""
        c = self._monitor_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()

        if w < 50 or h < 50:
            return

        neck_y = h / 2 - 25
        neck_h = 50
        c.create_rectangle(15, neck_y, w - 60, neck_y + neck_h,
                           fill="#1E2430", outline="#2A3040", width=1)

        fret_names = ["green_fret", "red_fret", "yellow_fret", "blue_fret", "orange_fret"]
        fret_count = len(fret_names)
        fret_area_w = w - 90
        spacing = fret_area_w / (fret_count + 1)

        self._fret_items = {}
        for i, name in enumerate(fret_names):
            cx = 15 + spacing * (i + 1)
            cy = h / 2
            r = min(16, neck_h / 2 - 4, spacing / 2 - 4)

            is_active = name in self._active_inputs
            color = FRET_COLORS[name]
            fill = color if is_active else "#2A3040"
            outline_c = color if is_active else "#3A4050"
            outline_w = 3 if is_active else 2

            item = c.create_oval(cx - r, cy - r, cx + r, cy + r,
                                 fill=fill, outline=outline_c, width=outline_w)
            self._fret_items[name] = item

            if is_active:
                glow_r = r + 5
                c.create_oval(cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r,
                              fill="", outline=color, width=1, stipple="gray25")

        strum_x = w - 35
        strum_cy = h / 2
        strum_up_active = "strum_up" in self._active_inputs
        strum_down_active = "strum_down" in self._active_inputs

        up_color = "#FFFFFF" if strum_up_active else "#3A4050"
        c.create_polygon(strum_x, strum_cy - 6, strum_x - 8, strum_cy - 18,
                         strum_x + 8, strum_cy - 18, fill=up_color, outline="")
        dn_color = "#FFFFFF" if strum_down_active else "#3A4050"
        c.create_polygon(strum_x, strum_cy + 6, strum_x - 8, strum_cy + 18,
                         strum_x + 8, strum_cy + 18, fill=dn_color, outline="")
        c.create_text(strum_x, strum_cy, text="S", fill=TEXT_DIM, font=(FONT_FAMILY, 8))


    # ═══════════════════════════════════════════════════════════════
    #  RIGHT PANEL (Tabs: Bindings, Settings)
    # ═══════════════════════════════════════════════════════════════

    def _build_right_panel(self):
        self.tabview = ctk.CTkTabview(self._right_panel, corner_radius=8,
                                      fg_color=BG_CARD,
                                      border_width=2, border_color=BORDER_COLOR,
                                      segmented_button_fg_color=BG_DARK,
                                      segmented_button_selected_color=BG_CARD_ALT,
                                      segmented_button_selected_hover_color=ACCENT_RED,
                                      text_color=TEXT_PRIMARY)
        self.tabview._segmented_button.configure(font=(FONT_FAMILY, 14, "italic"))
        self.tabview.pack(fill="both", expand=True)

        self.tab_bindings = self.tabview.add("Bindings")
        self.tab_settings = self.tabview.add("Settings")

        self._build_bindings_tab()
        self._build_settings_tab()

    def _build_bindings_tab(self):
        # Auto-Detect All Button at top
        top_frame = ctk.CTkFrame(self.tab_bindings, fg_color="transparent")
        top_frame.pack(fill="x", padx=8, pady=(8, 12))
        
        self._detect_all_btn = ctk.CTkButton(
            top_frame, text="INITIATE FULL SCAN", height=32,
            font=(FONT_FAMILY, 13, "italic"), corner_radius=6,
            fg_color="transparent", hover_color=BG_CARD_ALT,
            border_width=2, border_color=ACCENT_GREEN,
            text_color=ACCENT_GREEN,
            command=self._start_full_detection,
        )
        self._detect_all_btn.pack(side="left")

        # Scrollable area for rows
        table_scroll = ctk.CTkScrollableFrame(self.tab_bindings, fg_color="transparent")
        table_scroll.pack(fill="both", expand=True, padx=4)

        self._binding_rows = {}

        for i, input_name in enumerate(INPUT_ORDER):
            display = INPUT_DISPLAY[input_name]
            bg = BG_CARD if i % 2 == 0 else BG_CARD_ALT

            row = ctk.CTkFrame(table_scroll, fg_color=bg, corner_radius=0, height=36)
            row.pack(fill="x", pady=1)
            row.pack_propagate(False)

            # Color dot + label
            dot = ctk.CTkLabel(row, text="■", font=(FONT_FAMILY_UI, 12),
                               text_color=display["color"], width=20)
            dot.pack(side="left", padx=(12, 2))

            name_label = ctk.CTkLabel(
                row, text=display["label"].upper(),
                font=(FONT_FAMILY_UI, 11, "bold"), text_color=TEXT_PRIMARY, width=110, anchor="w",
            )
            name_label.pack(side="left")

            key_btn = ctk.CTkButton(
                row, text="...", width=80, height=24,
                font=(FONT_FAMILY_UI, 11, "bold"),
                fg_color=BG_DARK, hover_color=BG_CARD_ALT,
                border_width=1, border_color=BORDER_COLOR,
                text_color=TEXT_PRIMARY, corner_radius=4,
                command=lambda n=input_name: self._start_keyboard_rebind(n),
            )
            key_btn.pack(side="left", padx=(8, 4))

            detect_btn = ctk.CTkButton(
                row, text="SCAN", width=60, height=24,
                font=(FONT_FAMILY_UI, 11, "bold"),
                fg_color=BG_DARK, hover_color=BG_CARD_ALT,
                border_width=1, border_color=BORDER_COLOR,
                text_color=ACCENT_GREEN, corner_radius=4,
                command=lambda n=input_name: self._start_single_detect(n),
            )
            detect_btn.pack(side="left", padx=2)

            reset_btn = ctk.CTkButton(
                row, text="RST", width=30, height=24,
                font=(FONT_FAMILY_UI, 11, "bold"),
                fg_color=BG_DARK, hover_color=BG_CARD_ALT,
                border_width=1, border_color=ACCENT_RED,
                text_color=ACCENT_RED, corner_radius=4,
                command=lambda n=input_name: self._reset_binding(n),
            )
            reset_btn.pack(side="left", padx=(2, 12))

            status_label = ctk.CTkLabel(
                row, text="", font=(FONT_FAMILY_UI, 10), text_color=TEXT_DIM,
                width=80, anchor="e",
            )
            status_label.pack(side="right", padx=(0, 12))

            self._binding_rows[input_name] = {
                "row": row, "key_btn": key_btn, "detect_btn": detect_btn,
                "status_label": status_label, "dot": dot,
            }

    def _build_settings_tab(self):
        # Startup Settings
        su_group = ctk.CTkFrame(self.tab_settings, fg_color=BG_CARD_ALT, corner_radius=6, border_width=1, border_color=BORDER_COLOR)
        su_group.pack(fill="x", padx=8, pady=8)
        
        su_label = ctk.CTkLabel(su_group, text="STARTUP SEQUENCE", font=(FONT_FAMILY, 15, "italic"), text_color=TEXT_PRIMARY)
        su_label.pack(anchor="w", padx=12, pady=(8, 0))

        self._auto_start_var = ctk.BooleanVar(value=False)
        self._auto_start_cb = ctk.CTkCheckBox(
            su_group, text="BOOT ON OS START",
            font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_SECONDARY,
            variable=self._auto_start_var, command=self._on_auto_start_toggle,
            checkbox_width=20, checkbox_height=20, corner_radius=4,
            fg_color=ACCENT_RED, hover_color="#D10068", border_color=BORDER_COLOR,
        )
        self._auto_start_cb.pack(anchor="w", padx=16, pady=(8, 4))

        self._start_min_var = ctk.BooleanVar(value=False)
        self._start_min_cb = ctk.CTkCheckBox(
            su_group, text="BOOT MINIMIZED TO TRAY",
            font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_SECONDARY,
            variable=self._start_min_var, command=self._on_start_min_toggle,
            checkbox_width=20, checkbox_height=20, corner_radius=4,
            fg_color=ACCENT_RED, hover_color="#D10068", border_color=BORDER_COLOR,
        )
        self._start_min_cb.pack(anchor="w", padx=16, pady=(4, 4))

        self._close_to_tray_var = ctk.BooleanVar(value=False)
        self._close_to_tray_cb = ctk.CTkCheckBox(
            su_group, text="CLOSE TO TRAY INSTEAD OF TERMINATING",
            font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_SECONDARY,
            variable=self._close_to_tray_var, command=self._on_close_to_tray_toggle,
            checkbox_width=20, checkbox_height=20, corner_radius=4,
            fg_color=ACCENT_RED, hover_color="#D10068", border_color=BORDER_COLOR,
        )
        self._close_to_tray_cb.pack(anchor="w", padx=16, pady=(4, 12))

        # Whammy Settings
        w_group = ctk.CTkFrame(self.tab_settings, fg_color=BG_CARD_ALT, corner_radius=6, border_width=1, border_color=BORDER_COLOR)
        w_group.pack(fill="x", padx=8, pady=8)
        
        w_label = ctk.CTkLabel(w_group, text="WHAMMY CALIBRATION", font=(FONT_FAMILY, 15, "italic"), text_color=TEXT_PRIMARY)
        w_label.pack(anchor="w", padx=12, pady=(8, 0))
        
        desc = ctk.CTkLabel(w_group, text="Filters axis collisions from hardware noise.",
                            font=(FONT_FAMILY_UI, 10), text_color=TEXT_DIM)
        desc.pack(anchor="w", padx=12, pady=(2, 8))

        w_row1 = ctk.CTkFrame(w_group, fg_color="transparent")
        w_row1.pack(fill="x", padx=16, pady=(0, 4))
        
        lbl = ctk.CTkLabel(w_row1, text="DEADZONE THRESHOLD:", font=(FONT_FAMILY_UI, 11, "bold"), text_color=TEXT_SECONDARY)
        lbl.pack(side="left")
        self._whammy_dz_var = ctk.DoubleVar(value=0.3)
        self._whammy_slider = ctk.CTkSlider(
            w_row1, from_=0.05, to=0.8, variable=self._whammy_dz_var,
            width=160, height=16,
            fg_color=BG_DARK, progress_color=ACCENT_GREEN,
            button_color=ACCENT_GREEN, button_hover_color="#00B3CC",
            command=self._on_whammy_dz_change,
        )
        self._whammy_slider.pack(side="left", padx=12)
        self._whammy_dz_label = ctk.CTkLabel(w_row1, text="0.30", font=(FONT_FAMILY_UI, 12, "bold"), text_color=ACCENT_GREEN, width=40)
        self._whammy_dz_label.pack(side="left")

        w_row2 = ctk.CTkFrame(w_group, fg_color="transparent")
        w_row2.pack(fill="x", padx=16, pady=(8, 12))
        
        self._whammy_filter_var = ctk.BooleanVar(value=True)
        self._whammy_filter_cb = ctk.CTkCheckBox(
            w_row2, text="ENABLE COLLISION FILTER",
            font=(FONT_FAMILY_UI, 12, "bold"), text_color=TEXT_SECONDARY,
            variable=self._whammy_filter_var, command=self._on_whammy_filter_toggle,
            checkbox_width=20, checkbox_height=20, corner_radius=4,
            fg_color=ACCENT_RED, hover_color="#D10068", border_color=BORDER_COLOR,
        )
        self._whammy_filter_cb.pack(anchor="w")

    # ═══════════════════════════════════════════════════════════════
    #  PUBLIC UPDATE METHODS (called from main.py)
    # ═══════════════════════════════════════════════════════════════

    def update_controller_list(self, controllers: list, preferred_name: str):
        """Update the dropdown with available controllers."""
        if not controllers:
            self._ctrl_dropdown.configure(values=["No controllers found"])
            self._ctrl_dropdown.set("No controllers found")
            return

        values = [c["display"] for c in controllers]
        self._ctrl_dropdown.configure(values=values)
        
        # Select the active one
        selected = values[0]
        for v in values:
            if preferred_name and (preferred_name in v):
                selected = v
                break
        self._ctrl_dropdown.set(selected)

    def update_connection(self, connected: bool, name: str):
        self._controller_connected = connected
        self._controller_name = name

        if connected:
            self._ctrl_dot.configure(text_color=ACCENT_GREEN)
            self._ctrl_label.configure(text="Connected")
        else:
            self._ctrl_dot.configure(text_color=ACCENT_RED)
            self._ctrl_label.configure(text="Disconnected")

    def update_service_state(self, running: bool):
        self._service_running = running
        if running:
            self._svc_status.configure(text="● RUNNING", text_color=ACCENT_GREEN)
            self._service_btn.configure(
                text="⏹  Stop Service",
                fg_color=ACCENT_RED, hover_color="#D32F2F",
            )
        else:
            self._svc_status.configure(text="● STOPPED", text_color=ACCENT_RED)
            self._service_btn.configure(
                text="▶  Start Service",
                fg_color=ACCENT_GREEN, hover_color="#00C853",
            )

    def update_input_state(self, input_name: str, active: bool):
        if active:
            self._active_inputs.add(input_name)
        else:
            self._active_inputs.discard(input_name)

        self._draw_monitor()

        if input_name in self._binding_rows:
            row_data = self._binding_rows[input_name]
            if active:
                row_data["dot"].configure(font=(FONT_FAMILY, 16, "bold"))
                row_data["status_label"].configure(text="◄ ACTIVE", text_color=ACCENT_GREEN)
            else:
                row_data["dot"].configure(font=(FONT_FAMILY, 12))
                row_data["status_label"].configure(text="")

    def update_bindings_display(self, bindings: dict, controller_map: dict):
        for input_name, row_data in self._binding_rows.items():
            key_str = bindings.get(input_name, DEFAULT_BINDINGS.get(input_name, "?"))
            display = KeyboardSender.get_display_name(key_str)
            row_data["key_btn"].configure(text=display)

            if input_name in controller_map:
                mapping = controller_map[input_name]
                type_str = mapping.get("type", "?")
                idx = mapping.get("index", "?")
                row_data["status_label"].configure(
                    text=f"{type_str}:{idx}", text_color=TEXT_DIM
                )

    def update_settings_display(self, config: dict):
        self._auto_start_var.set(config.get("auto_start", False))
        self._start_min_var.set(config.get("start_minimized", False))
        self._close_to_tray_var.set(config.get("close_to_tray", False))
        self._whammy_dz_var.set(config.get("whammy_deadzone", 0.3))
        self._whammy_dz_label.configure(text=f"{config.get('whammy_deadzone', 0.3):.2f}")
        self._whammy_filter_var.set(config.get("whammy_collision_filter", True))

    # ═══════════════════════════════════════════════════════════════
    #  DETECTION WIZARD
    # ═══════════════════════════════════════════════════════════════

    def show_detection_wizard(self, input_name: str, step: int, total: int):
        self.tabview.set("Bindings")
        display = INPUT_DISPLAY[input_name]
        for name, row_data in self._binding_rows.items():
            if name == input_name:
                row_data["row"].configure(border_width=2, border_color=ACCENT_AMBER)
                row_data["status_label"].configure(
                    text=f"Press now! ({step}/{total})",
                    text_color=ACCENT_AMBER,
                )
                row_data["detect_btn"].configure(
                    text="...",
                    text_color=ACCENT_AMBER,
                    fg_color="#2D2200",
                )
            else:
                row_data["row"].configure(border_width=0)
                if name not in self._active_inputs:
                    row_data["status_label"].configure(text="")
                row_data["detect_btn"].configure(
                    text="Detect",
                    text_color=ACCENT_AMBER,
                    fg_color="#21262D",
                )

    def end_detection_display(self):
        for name, row_data in self._binding_rows.items():
            row_data["row"].configure(border_width=0)
            row_data["detect_btn"].configure(
                text="Detect",
                text_color=ACCENT_AMBER,
                fg_color="#21262D",
            )
            row_data["status_label"].configure(text="")

    # ═══════════════════════════════════════════════════════════════
    #  UI EVENT HANDLERS
    # ═══════════════════════════════════════════════════════════════

    def _on_ctrl_dropdown_change(self, value: str):
        if self.on_controller_selected and value != "No controllers found" and value != "Searching...":
            self.on_controller_selected(value)

    def _toggle_service(self):
        if self.on_toggle_service:
            self.on_toggle_service()

    def _start_full_detection(self):
        if self.on_start_detection:
            self.on_start_detection(None)

    def _start_single_detect(self, input_name: str):
        if self.on_start_detection:
            self.on_start_detection(input_name)

    def _start_keyboard_rebind(self, input_name: str):
        self._detecting_key_for = input_name
        row_data = self._binding_rows[input_name]
        row_data["key_btn"].configure(
            text="Press...", fg_color="#2D2200", border_color=ACCENT_AMBER,
        )
        self.focus_force()

    def _on_key_press(self, event):
        if self._detecting_key_for is None:
            return
        input_name = self._detecting_key_for
        self._detecting_key_for = None
        key_str = self._tkinter_keysym_to_key(event)
        if key_str and self.on_rebind_key:
            self.on_rebind_key(input_name, key_str)
        row_data = self._binding_rows[input_name]
        row_data["key_btn"].configure(fg_color="#21262D", border_color=BORDER_COLOR)

    def _tkinter_keysym_to_key(self, event) -> str | None:
        keysym = event.keysym.lower()
        keysym_map = {
            "up": "up", "down": "down", "left": "left", "right": "right",
            "space": "space", "return": "enter", "tab": "tab", "escape": "esc", 
            "backspace": "backspace", "delete": "delete", "shift_l": "shift", 
            "shift_r": "shift", "control_l": "ctrl", "control_r": "ctrl",
            "alt_l": "alt", "alt_r": "alt", "home": "home", "end": "end",
            "prior": "pageup", "next": "pagedown", "insert": "insert", 
            "caps_lock": "capslock",
        }
        if keysym in keysym_map: return keysym_map[keysym]
        if keysym.startswith("f") and keysym[1:].isdigit(): return keysym
        if len(event.char) == 1 and event.char.isprintable(): return event.char.lower()
        return None

    def _reset_binding(self, input_name: str):
        if self.on_reset_binding: self.on_reset_binding(input_name)

    def _on_auto_start_toggle(self):
        if self.on_auto_start_change: self.on_auto_start_change(self._auto_start_var.get())

    def _on_start_min_toggle(self):
        if self.on_start_minimized_change: self.on_start_minimized_change(self._start_min_var.get())

    def _on_close_to_tray_toggle(self):
        if self.on_close_to_tray_change: self.on_close_to_tray_change(self._close_to_tray_var.get())

    def _on_whammy_dz_change(self, value):
        self._whammy_dz_label.configure(text=f"{value:.2f}")

    def _on_whammy_filter_toggle(self):
        pass

    def get_whammy_settings(self) -> dict:
        return {
            "whammy_deadzone": round(self._whammy_dz_var.get(), 2),
            "whammy_collision_filter": self._whammy_filter_var.get(),
        }

    def _on_close(self):
        if self.on_close: self.on_close()
        else: self.withdraw()
