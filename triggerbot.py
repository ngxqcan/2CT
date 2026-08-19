import os
import sys
import random
import string
import json
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
from shared_module import TriggerBotCore, UnifiedMouseDriver

if sys.platform == "win32":
    import ctypes
    try:
        ctypes.windll.kernel32.FreeConsole()
    except Exception:
        pass
    try:
        import winsound
    except Exception:
        winsound = None
else:
    winsound = None

from pynput.keyboard import Controller, Listener as KeyListener, Key, KeyCode
from pynput.mouse import Listener as MouseListener, Button as MouseButton

CONFIG_PATH = "config.json"
KEY_DOC_URL = "https://docs.microsoft.com/windows/win32/inputdev/virtual-key-codes"
KEY_OPTIONS = [
    *[chr(c) for c in range(ord("A"), ord("Z")+1)],
    *[str(d) for d in range(0, 10)],
    *[f"F{i}" for i in range(1, 13)],
    "Left", "Right", "Up", "Down", "Return", "Escape", "Space",
    "XBUTTON1", "XBUTTON2", "k"
]
BONE_OPTIONS = ["Head", "Neck", "Shoulder", "Body", "Auto"]
COLOR_OPTIONS = ["Purple", "Yellow", "Red", "Custom"]

WINDOW_TITLES = [
    "System Configuration", "Resource Monitor", "Performance Monitor", 
    "Network Settings", "Windows Core Utility", "Calculator", "Notepad", 
    "Display Calibration", "Device Diagnostics", "Task Services"
]

def generate_random_string(length=8):
    return "".join(random.choices(string.ascii_letters + string.digits, k=length))

def generate_window_title():
    base = random.choice(WINDOW_TITLES)
    return f"{base} v2.4 ({generate_random_string(4)})"

class TriggerBotUI:
    def __init__(self, root):
        self.root = root
        self.root.title(generate_window_title())
        self.root.resizable(False, False)

        # Load config and core
        try:
            with open(CONFIG_PATH) as f:
                self.config = json.load(f)
        except Exception:
            self.config = {}

        self.core = TriggerBotCore(CONFIG_PATH)
        self.running = False
        self.mode_active = False

        # Hotkey tracking
        self.kb_hotkey = None
        self.mouse_hotkey = None
        
        # Build UI layout
        self.build_ui()
        self._parse_hotkey()
        self.setup_listeners()
        
        # FPS update thread
        threading.Thread(target=self.update_fps_display, daemon=True).start()

    def _parse_hotkey(self):
        name = self.hotkey_var.get()
        if name.upper() == "XBUTTON1":
            self.mouse_hotkey = MouseButton.x1
            self.kb_hotkey = None
        elif name.upper() == "XBUTTON2":
            self.mouse_hotkey = MouseButton.x2
            self.kb_hotkey = None
        else:
            self.mouse_hotkey = None
            lower = name.lower()
            try:
                self.kb_hotkey = getattr(Key, lower)
            except AttributeError:
                self.kb_hotkey = KeyCode.from_char(lower)

    def build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8, pady=6)
        
        # Tab 1: Connection & Mode
        tab_conn = ttk.Frame(notebook, padding=8)
        notebook.add(tab_conn, text="Connection & Keys")
        self._build_conn_tab(tab_conn)

        # Tab 2: Multi-Bone & Colors
        tab_target = ttk.Frame(notebook, padding=8)
        notebook.add(tab_target, text="Bones & Color")
        self._build_target_tab(tab_target)

        # Tab 3: Anti-Shake & Aim Assist
        tab_aim = ttk.Frame(notebook, padding=8)
        notebook.add(tab_aim, text="Aim & Anti-Shake")
        self._build_aim_tab(tab_aim)

        # Tab 4: Recoil Control (RCS)
        tab_rcs = ttk.Frame(notebook, padding=8)
        notebook.add(tab_rcs, text="Recoil (RCS)")
        self._build_rcs_tab(tab_rcs)

        # Bottom Bar: Actions & Telemetry
        bottom = ttk.Frame(self.root, padding=8)
        bottom.pack(fill="x", padx=8, pady=(0, 6))

        self.start_btn = tk.Button(bottom, text="Start Bot", bg="#2e7d32", fg="white", font=("Arial", 10, "bold"),
                                   width=14, height=1, relief="raised", command=self.toggle)
        self.start_btn.pack(side="left", padx=5)

        self.save_btn = tk.Button(bottom, text="Save Config", bg="#1565c0", fg="white", font=("Arial", 9, "bold"),
                                  width=12, height=1, relief="raised", command=self.save_config)
        self.save_btn.pack(side="left", padx=5)

        self.status_label = tk.Label(bottom, text="Status: Stopped", fg="#c62828", font=("Arial", 9, "bold"))
        self.status_label.pack(side="left", padx=10)

        self.fps_label = tk.Label(bottom, text="0.0 FPS", fg="#424242", font=("Arial", 9, "bold"))
        self.fps_label.pack(side="right", padx=5)

    def _build_conn_tab(self, parent):
        pad = {"padx": 5, "pady": 3}
        
        # Method
        ttk.Label(parent, text="Output Method:").grid(row=0, column=0, sticky="w", **pad)
        self.method_var = tk.StringVar(value=self.config.get("method", "kmnet"))
        m_cb = ttk.OptionMenu(parent, self.method_var, self.method_var.get(), "kmnet", "key", command=lambda _: self.update_visibility())
        m_cb.grid(row=0, column=1, sticky="ew", **pad)

        # Key Frame
        self.key_frame = ttk.LabelFrame(parent, text="Keyboard Fire Key", padding=5)
        ttk.Label(self.key_frame, text="Fire Key:").grid(row=0, column=0, sticky="w", **pad)
        self.key_var = tk.StringVar(value=self.config.get("trigger_key", "k"))
        ttk.Combobox(self.key_frame, values=KEY_OPTIONS, textvariable=self.key_var, width=12).grid(row=0, column=1, sticky="ew", **pad)
        self.key_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=4)

        # KMNet Frame
        self.km_frame = ttk.LabelFrame(parent, text="Kmbox NET Hardware Settings", padding=5)
        ttk.Label(self.km_frame, text="IP:").grid(row=0, column=0, sticky="w", **pad)
        self.ip_var = tk.StringVar(value=str(self.config.get("ip", "192.168.2.188")))
        ttk.Entry(self.km_frame, textvariable=self.ip_var, width=15).grid(row=0, column=1, sticky="ew", **pad)

        ttk.Label(self.km_frame, text="Port:").grid(row=1, column=0, sticky="w", **pad)
        self.port_var = tk.StringVar(value=str(self.config.get("port", 16896)))
        ttk.Entry(self.km_frame, textvariable=self.port_var, width=15).grid(row=1, column=1, sticky="ew", **pad)

        ttk.Label(self.km_frame, text="UUID:").grid(row=2, column=0, sticky="w", **pad)
        self.uuid_var = tk.StringVar(value=str(self.config.get("uuid", "46405c53")))
        ttk.Entry(self.km_frame, textvariable=self.uuid_var, width=15).grid(row=2, column=1, sticky="ew", **pad)
        self.km_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=4)

        # Mode Frame
        mode_frame = ttk.LabelFrame(parent, text="Activation Mode", padding=5)
        ttk.Label(mode_frame, text="Mode:").grid(row=0, column=0, sticky="w", **pad)
        self.mode_var = tk.StringVar(value=self.config.get("mode", "always"))
        ttk.OptionMenu(mode_frame, self.mode_var, self.mode_var.get(), "always", "toggle", "hold", command=lambda _: self.update_visibility()).grid(row=0, column=1, sticky="ew", **pad)

        self.hotkey_frame = ttk.Frame(mode_frame)
        ttk.Label(self.hotkey_frame, text="Hotkey:").grid(row=0, column=0, sticky="w", **pad)
        self.hotkey_var = tk.StringVar(value=self.config.get("hotkey", "T"))
        ttk.Combobox(self.hotkey_frame, values=KEY_OPTIONS, textvariable=self.hotkey_var, width=12).grid(row=0, column=1, sticky="ew", **pad)
        self.hotkey_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        mode_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=4)

        self.update_visibility()

    def _build_target_tab(self, parent):
        pad = {"padx": 5, "pady": 3}

        # Multi-Bone Selector
        bone_frame = ttk.LabelFrame(parent, text="Body Part Detection (Multi-Bone)", padding=6)
        ttk.Label(bone_frame, text="Target Bone:").grid(row=0, column=0, sticky="w", **pad)
        self.target_bone_var = tk.StringVar(value=self.config.get("target_bone", "Head"))
        ttk.OptionMenu(bone_frame, self.target_bone_var, self.target_bone_var.get(), *BONE_OPTIONS).grid(row=0, column=1, sticky="ew", **pad)

        ttk.Label(bone_frame, text="Head Offset (px):").grid(row=1, column=0, sticky="w", **pad)
        self.head_offset_var = tk.IntVar(value=self.config.get("head_offset", 6))
        ttk.Scale(bone_frame, from_=2, to=15, variable=self.head_offset_var, orient="horizontal").grid(row=1, column=1, sticky="ew", **pad)
        ttk.Label(bone_frame, textvariable=self.head_offset_var, width=3).grid(row=1, column=2, **pad)
        bone_frame.pack(fill="x", pady=4)

        # Enemy Color
        color_frame = ttk.LabelFrame(parent, text="Enemy Outline Color", padding=6)
        ttk.Label(color_frame, text="Color Preset:").grid(row=0, column=0, sticky="w", **pad)
        self.color_name_var = tk.StringVar(value=self.config.get("target_color_name", "Purple"))
        ttk.OptionMenu(color_frame, self.color_name_var, self.color_name_var.get(), *COLOR_OPTIONS).grid(row=0, column=1, sticky="ew", **pad)

        ttk.Label(color_frame, text="Color Tolerance:").grid(row=1, column=0, sticky="w", **pad)
        self.color_tol_var = tk.IntVar(value=self.config.get("target_color_tolerance", 60))
        ttk.Scale(color_frame, from_=20, to=100, variable=self.color_tol_var, orient="horizontal").grid(row=1, column=1, sticky="ew", **pad)
        ttk.Label(color_frame, textvariable=self.color_tol_var, width=3).grid(row=1, column=2, **pad)
        color_frame.pack(fill="x", pady=4)

        # Trigger Zone Size
        zone_frame = ttk.LabelFrame(parent, text="Detection Region", padding=6)
        ttk.Label(zone_frame, text="Zone Size (px):").grid(row=0, column=0, sticky="w", **pad)
        self.zone_size_var = tk.IntVar(value=self.config.get("trigger_zone_size", 60))
        ttk.Scale(zone_frame, from_=30, to=120, variable=self.zone_size_var, orient="horizontal").grid(row=0, column=1, sticky="ew", **pad)
        ttk.Label(zone_frame, textvariable=self.zone_size_var, width=3).grid(row=0, column=2, **pad)
        zone_frame.pack(fill="x", pady=4)

    def _build_aim_tab(self, parent):
        pad = {"padx": 5, "pady": 3}

        # Aim Master Switch
        self.aim_enabled_var = tk.BooleanVar(value=bool(self.config.get("aim_enabled", True)))
        ttk.Checkbutton(parent, text="Enable Smooth Aim Assist", variable=self.aim_enabled_var).pack(anchor="w", pady=3)

        # Sensitivity & Smoothing
        param_frame = ttk.LabelFrame(parent, text="Aim Precision & Speed", padding=6)
        
        ttk.Label(param_frame, text="In-Game Sensitivity:").grid(row=0, column=0, sticky="w", **pad)
        self.sens_var = tk.DoubleVar(value=self.config.get("sensitivity", 0.35))
        ttk.Scale(param_frame, from_=0.05, to=2.0, variable=self.sens_var, orient="horizontal").grid(row=0, column=1, sticky="ew", **pad)
        sens_lbl = ttk.Label(param_frame, text=f"{self.sens_var.get():.2f}", width=4)
        sens_lbl.grid(row=0, column=2, **pad)
        self.sens_var.trace_add("write", lambda *args: sens_lbl.config(text=f"{self.sens_var.get():.2f}"))

        ttk.Label(param_frame, text="Aim Smoothing:").grid(row=1, column=0, sticky="w", **pad)
        self.smooth_var = tk.DoubleVar(value=self.config.get("smoothing", 0.20))
        ttk.Scale(param_frame, from_=0.01, to=0.85, variable=self.smooth_var, orient="horizontal").grid(row=1, column=1, sticky="ew", **pad)
        smooth_lbl = ttk.Label(param_frame, text=f"{self.smooth_var.get():.2f}", width=4)
        smooth_lbl.grid(row=1, column=2, **pad)
        self.smooth_var.trace_add("write", lambda *args: smooth_lbl.config(text=f"{self.smooth_var.get():.2f}"))
        param_frame.pack(fill="x", pady=4)

        # Anti-Shake Stabilization
        shake_frame = ttk.LabelFrame(parent, text="Anti-Shake & Deadzone (Fix Jitter)", padding=6)
        self.anti_shake_var = tk.BooleanVar(value=bool(self.config.get("anti_shake_enabled", True)))
        ttk.Checkbutton(shake_frame, text="Enable Anti-Shake (EMA Sub-pixel Filter)", variable=self.anti_shake_var).grid(row=0, column=0, columnspan=3, sticky="w", **pad)

        ttk.Label(shake_frame, text="Micro-Deadzone (px):").grid(row=1, column=0, sticky="w", **pad)
        self.deadzone_var = tk.DoubleVar(value=self.config.get("deadzone", 1.0))
        ttk.Scale(shake_frame, from_=0.5, to=4.0, variable=self.deadzone_var, orient="horizontal").grid(row=1, column=1, sticky="ew", **pad)
        dz_lbl = ttk.Label(shake_frame, text=f"{self.deadzone_var.get():.1f}", width=4)
        dz_lbl.grid(row=1, column=2, **pad)
        self.deadzone_var.trace_add("write", lambda *args: dz_lbl.config(text=f"{self.deadzone_var.get():.1f}"))
        shake_frame.pack(fill="x", pady=4)

    def _build_rcs_tab(self, parent):
        pad = {"padx": 5, "pady": 3}

        self.rcs_enabled_var = tk.BooleanVar(value=bool(self.config.get("rcs_enabled", True)))
        ttk.Checkbutton(parent, text="Enable Recoil Control System (RCS)", variable=self.rcs_enabled_var).pack(anchor="w", pady=3)

        rcs_frame = ttk.LabelFrame(parent, text="Recoil Compensation Settings", padding=6)

        ttk.Label(rcs_frame, text="Vertical Pull (Pitch):").grid(row=0, column=0, sticky="w", **pad)
        self.rcs_pitch_var = tk.DoubleVar(value=self.config.get("rcs_pitch", 2.5))
        ttk.Scale(rcs_frame, from_=0.0, to=8.0, variable=self.rcs_pitch_var, orient="horizontal").grid(row=0, column=1, sticky="ew", **pad)
        pitch_lbl = ttk.Label(rcs_frame, text=f"{self.rcs_pitch_var.get():.1f}", width=4)
        pitch_lbl.grid(row=0, column=2, **pad)
        self.rcs_pitch_var.trace_add("write", lambda *args: pitch_lbl.config(text=f"{self.rcs_pitch_var.get():.1f}"))

        ttk.Label(rcs_frame, text="Horizontal Sway (Yaw):").grid(row=1, column=0, sticky="w", **pad)
        self.rcs_yaw_var = tk.DoubleVar(value=self.config.get("rcs_yaw", 0.0))
        ttk.Scale(rcs_frame, from_=0.0, to=4.0, variable=self.rcs_yaw_var, orient="horizontal").grid(row=1, column=1, sticky="ew", **pad)
        yaw_lbl = ttk.Label(rcs_frame, text=f"{self.rcs_yaw_var.get():.1f}", width=4)
        yaw_lbl.grid(row=1, column=2, **pad)
        self.rcs_yaw_var.trace_add("write", lambda *args: yaw_lbl.config(text=f"{self.rcs_yaw_var.get():.1f}"))

        ttk.Label(rcs_frame, text="Start Delay (ms):").grid(row=2, column=0, sticky="w", **pad)
        self.rcs_delay_var = tk.IntVar(value=int(self.config.get("rcs_start_delay_ms", 100)))
        ttk.Scale(rcs_frame, from_=0, to=250, variable=self.rcs_delay_var, orient="horizontal").grid(row=2, column=1, sticky="ew", **pad)
        delay_lbl = ttk.Label(rcs_frame, text=f"{self.rcs_delay_var.get()}", width=4)
        delay_lbl.grid(row=2, column=2, **pad)
        self.rcs_delay_var.trace_add("write", lambda *args: delay_lbl.config(text=f"{self.rcs_delay_var.get()}"))

        rcs_frame.pack(fill="x", pady=4)

        # Trigger Durations
        time_frame = ttk.LabelFrame(parent, text="Trigger Press Durations", padding=6)
        ttk.Label(time_frame, text="Press Duration (ms):").grid(row=0, column=0, sticky="w", **pad)
        self.press_min_var = tk.IntVar(value=self.config.get("press_release_min_ms", 80))
        self.press_max_var = tk.IntVar(value=self.config.get("press_release_max_ms", 100))
        ttk.Entry(time_frame, textvariable=self.press_min_var, width=5).grid(row=0, column=1, **pad)
        ttk.Label(time_frame, text="-").grid(row=0, column=2)
        ttk.Entry(time_frame, textvariable=self.press_max_var, width=5).grid(row=0, column=3, **pad)
        time_frame.pack(fill="x", pady=4)

    def update_visibility(self):
        method = self.method_var.get()
        if method == "kmnet":
            self.key_frame.grid_remove()
            self.km_frame.grid()
        else:
            self.km_frame.grid_remove()
            self.key_frame.grid()
            
        if self.mode_var.get() == "always":
            self.hotkey_frame.grid_remove()
        else:
            self.hotkey_frame.grid()

    def setup_listeners(self):
        def on_press(key):
            if key == self.kb_hotkey:
                if self.mode_var.get() == "toggle":
                    self.mode_active = not self.mode_active
                    if winsound:
                        winsound.Beep(800 if self.mode_active else 600, 50)
                    self.update_status()
                elif self.mode_var.get() == "hold":
                    self.mode_active = True
                    self.update_status()

        def on_release(key):
            if key == self.kb_hotkey and self.mode_var.get() == "hold":
                self.mode_active = False
                self.update_status()

        def on_click(x, y, button, pressed):
            if button == self.mouse_hotkey:
                if pressed:
                    if self.mode_var.get() == "toggle":
                        self.mode_active = not self.mode_active
                        if winsound:
                            winsound.Beep(800 if self.mode_active else 600, 50)
                        self.update_status()
                    elif self.mode_var.get() == "hold":
                        self.mode_active = True
                        self.update_status()
                else:
                    if self.mode_var.get() == "hold":
                        self.mode_active = False
                        self.update_status()

        KeyListener(on_press=on_press, on_release=on_release, daemon=True).start()
        MouseListener(on_click=on_click, daemon=True).start()

    def update_fps_display(self):
        while True:
            if self.running:
                fps = self.core.get_fps()
                self.fps_label.config(text=f"{fps:.1f} FPS")
            time.sleep(0.5)

    def update_status(self):
        if not self.running:
            self.status_label.config(text="Status: Stopped", fg="#c62828")
        elif self.mode_var.get() == "always":
            self.status_label.config(text="Status: Always Active", fg="#2e7d32")
        elif self.mode_var.get() == "toggle":
            status = "Status: Toggle [ON]" if self.mode_active else "Status: Toggle [OFF]"
            self.status_label.config(text=status, fg="#2e7d32" if self.mode_active else "#f57f17")
        else:
            status = "Status: Hold [ACTIVE]" if self.mode_active else "Status: Hold [WAITING]"
            self.status_label.config(text=status, fg="#2e7d32" if self.mode_active else "#f57f17")

    def save_config(self):
        try:
            with open(CONFIG_PATH) as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

        cfg.update({
            "method": self.method_var.get(),
            "trigger_key": self.key_var.get(),
            "ip": self.ip_var.get(),
            "port": int(self.port_var.get() or 16896),
            "uuid": self.uuid_var.get(),
            "mode": self.mode_var.get(),
            "hotkey": self.hotkey_var.get(),
            "target_bone": self.target_bone_var.get(),
            "head_offset": self.head_offset_var.get(),
            "target_color_name": self.color_name_var.get(),
            "target_color_tolerance": self.color_tol_var.get(),
            "trigger_zone_size": self.zone_size_var.get(),
            "aim_enabled": self.aim_enabled_var.get(),
            "sensitivity": round(self.sens_var.get(), 3),
            "smoothing": round(self.smooth_var.get(), 3),
            "anti_shake_enabled": self.anti_shake_var.get(),
            "deadzone": round(self.deadzone_var.get(), 2),
            "rcs_enabled": self.rcs_enabled_var.get(),
            "rcs_pitch": round(self.rcs_pitch_var.get(), 2),
            "rcs_yaw": round(self.rcs_yaw_var.get(), 2),
            "rcs_start_delay_ms": self.rcs_delay_var.get(),
            "press_release_min_ms": self.press_min_var.get(),
            "press_release_max_ms": self.press_max_var.get()
        })

        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=4)
            
        self.core.reload_config()
        self._parse_hotkey()
        messagebox.showinfo("Config Saved", "Settings saved and reloaded successfully!")

    def toggle(self):
        self.running = not self.running
        self.start_btn.config(
            text="Stop Bot" if self.running else "Start Bot",
            bg="#c62828" if self.running else "#2e7d32"
        )
        self.update_status()
        if self.running:
            self.core.start_capture()
            threading.Thread(target=self.loop, daemon=True).start()
        else:
            self.core.stop_capture()

    def loop(self):
        last_fire = 0.0
        kb = Controller()
        acc_x = 0.0
        acc_y = 0.0

        while self.running:
            is_active = (self.mode_var.get() == "always" or self.mode_active)
            if not is_active:
                time.sleep(0.005)
                continue

            target_data = self.core.get_target_data()
            should_fire = self.core.get_should_fire_state()
            now = time.time()

            # 1. Aim Assist to Target Bone
            if self.core.aim_enabled and target_data.get("found", False):
                size = self.core.trigger_zone_size * 2
                cx, cy = size // 2, size // 2
                tx, ty = target_data["target_pt"]

                step_x, step_y = self.core.calculate_aim_step(cx, cy, tx, ty)
                acc_x += step_x
                acc_y += step_y

                dx = int(round(acc_x))
                dy = int(round(acc_y))
                if dx != 0 or dy != 0:
                    acc_x -= dx
                    acc_y -= dy
                    self.core.mouse.move(dx, dy)

            # 2. Recoil Control System (RCS)
            if self.core.rcs_enabled and self.core.is_spraying:
                rcs_yaw, rcs_pitch = self.core.calculate_rcs_step(now)
                acc_x += rcs_yaw
                acc_y += rcs_pitch
                dx = int(round(acc_x))
                dy = int(round(acc_y))
                if dx != 0 or dy != 0:
                    acc_x -= dx
                    acc_y -= dy
                    self.core.mouse.move(dx, dy)

            # 3. Triggerbot Execution
            cooldown = max(self.core.delay_after_shoot_min_ms, 20) / 1000.0
            if should_fire and (now - last_fire) > cooldown:
                last_fire = now
                dur = random.uniform(self.press_min_var.get(), self.press_max_var.get()) / 1000.0
                
                # Start RCS tracking
                self.core.start_spray()
                
                if self.method_var.get() == "kmnet":
                    self.core.mouse.mouse_down("left")
                    time.sleep(dur)
                    self.core.mouse.mouse_up("left")
                else:
                    key = self.key_var.get()
                    kb.press(key)
                    time.sleep(dur)
                    kb.release(key)
                    
                self.core.stop_spray()
                time.sleep(random.uniform(self.core.delay_after_shoot_min_ms, self.core.delay_after_shoot_max_ms) / 1000.0)

            time.sleep(0.001)

if __name__ == "__main__":
    root = tk.Tk()
    app = TriggerBotUI(root)
    root.mainloop()
