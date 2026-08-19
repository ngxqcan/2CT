# shared_module.py
# Enhanced 2CT Core: Multi-Bone Detection, Anti-Shake Filter & Recoil Control System (RCS)

import os
import sys
import json
import time
import math
import threading
import numpy as np
import cv2
import mss
from numba import njit, prange

# ---------------------------------------------------------------------------
# High Performance Numba Ray Tracing & Color Processing
# ---------------------------------------------------------------------------
@njit(parallel=True)
def trace_rays_optimized(mask, cx, cy, directions, max_distance):
    """
    Trace rays in multiple directions simultaneously using Numba acceleration.
    """
    h, w = mask.shape
    results = np.zeros(len(directions), dtype=np.bool_)
    
    for i in prange(len(directions)):
        dx, dy = directions[i]
        for step in range(1, max_distance + 1):
            x = int(cx + dx * step)
            y = int(cy + dy * step)
            
            if 0 <= x < w and 0 <= y < h and mask[y, x]:
                results[i] = True
                break
                
    return results

@njit
def create_color_mask_fast(img, B0, G0, R0, tol):
    """Numba-optimized color mask creation"""
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=np.bool_)
    
    for y in prange(h):
        for x in prange(w):
            B, G, R = img[y, x]
            if (B >= B0 - tol) and (B <= B0 + tol) and \
               (G >= G0 - tol) and (G <= G0 + tol) and \
               (R >= R0 - tol) and (R <= R0 + tol):
                mask[y, x] = True
    return mask

# ---------------------------------------------------------------------------
# Hardware & Software Mouse Controller (kmNet + Win32/Logitech/Fallback)
# ---------------------------------------------------------------------------
class KmNetController:
    """Wrapper for Kmbox NET hardware driver with dynamic python module loading"""
    def __init__(self, ip="192.168.2.188", port=16896, uuid="46405c53"):
        self.ip = ip
        self.port = int(port) if port else 16896
        self.uuid = str(uuid)
        self.kmnet = None
        self.connected = False
        self.is_windows = sys.platform == "win32"
        self._load_module()

    def _load_module(self):
        module_dir = os.path.join(os.path.dirname(__file__), "module")
        if os.path.isdir(module_dir) and module_dir not in sys.path:
            sys.path.insert(0, module_dir)
            
        try:
            import kmNet
            self.kmnet = kmNet
            ret = self.kmnet.init(str(self.ip), str(self.port), str(self.uuid))
            if ret == 0 or ret is None:
                self.connected = True
                print(f"[kmNet] Connected successfully to {self.ip}:{self.port}")
            else:
                print(f"[kmNet] Init returned status code: {ret}")
        except Exception as e:
            self.connected = False

    def connect(self, ip, port, uuid):
        self.ip = str(ip)
        self.port = int(port) if port else 16896
        self.uuid = str(uuid)
        if self.kmnet:
            try:
                ret = self.kmnet.init(str(self.ip), str(self.port), str(self.uuid))
                self.connected = (ret == 0 or ret is None)
            except Exception:
                self.connected = False
        else:
            self._load_module()
        return self.connected

    def move(self, dx, dy):
        if self.connected and self.kmnet:
            try:
                self.kmnet.move(int(round(dx)), int(round(dy)))
                return True
            except Exception:
                pass
        return False

    def enc_move(self, dx, dy):
        if self.connected and self.kmnet and hasattr(self.kmnet, "enc_move"):
            try:
                self.kmnet.enc_move(int(round(dx)), int(round(dy)))
                return True
            except Exception:
                pass
        return self.move(dx, dy)

    def mouse_down(self, button="left"):
        if self.connected and self.kmnet:
            try:
                if button == "left":
                    self.kmnet.left(1)
                elif button == "right":
                    self.kmnet.right(1)
                elif button == "middle":
                    self.kmnet.middle(1)
                return True
            except Exception:
                pass
        return False

    def mouse_up(self, button="left"):
        if self.connected and self.kmnet:
            try:
                if button == "left":
                    self.kmnet.left(0)
                elif button == "right":
                    self.kmnet.right(0)
                elif button == "middle":
                    self.kmnet.middle(0)
                return True
            except Exception:
                pass
        return False


class UnifiedMouseDriver:
    """Unified Mouse & Input controller supporting kmNet and Win32 ctypes"""
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010

    def __init__(self, method="kmnet", ip="192.168.2.188", port=16896, uuid="46405c53"):
        self.method = method.lower()
        self.is_windows = sys.platform == "win32"
        self.is_left_down = False
        self.kmnet_ctrl = KmNetController(ip, port, uuid)
        
    def set_method(self, method, ip=None, port=None, uuid=None):
        self.method = method.lower()
        if ip and port and uuid:
            self.kmnet_ctrl.connect(ip, port, uuid)

    def move(self, dx, dy):
        dx_i = int(round(dx))
        dy_i = int(round(dy))
        if dx_i == 0 and dy_i == 0:
            return

        if self.method == "kmnet" and self.kmnet_ctrl.connected:
            if self.kmnet_ctrl.move(dx_i, dy_i):
                return

        # Fallback to direct Win32 mouse_event
        if self.is_windows:
            try:
                import ctypes
                ctypes.windll.user32.mouse_event(self.MOUSEEVENTF_MOVE, dx_i, dy_i, 0, 0)
            except Exception:
                pass

    def mouse_down(self, button="left"):
        if button == "left":
            self.is_left_down = True
            
        if self.method == "kmnet" and self.kmnet_ctrl.connected:
            if self.kmnet_ctrl.mouse_down(button):
                return

        if self.is_windows:
            try:
                import ctypes
                flag = self.MOUSEEVENTF_LEFTDOWN if button == "left" else self.MOUSEEVENTF_RIGHTDOWN
                ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)
            except Exception:
                pass

    def mouse_up(self, button="left"):
        if button == "left":
            self.is_left_down = False

        if self.method == "kmnet" and self.kmnet_ctrl.connected:
            if self.kmnet_ctrl.mouse_up(button):
                return

        if self.is_windows:
            try:
                import ctypes
                flag = self.MOUSEEVENTF_LEFTUP if button == "left" else self.MOUSEEVENTF_RIGHTUP
                ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)
            except Exception:
                pass

    def click(self, button="left", delay=0.015):
        self.mouse_down(button)
        if delay > 0:
            time.sleep(delay)
        self.mouse_up(button)

    def close(self):
        if self.is_left_down:
            self.mouse_up("left")

# ---------------------------------------------------------------------------
# Core Detection, Anti-Shake & RCS Engine
# ---------------------------------------------------------------------------
class TriggerBotCore:
    COLOR_PRESETS = {
        "Purple": {
            "hsv_lower": np.array([140, 105, 120]),
            "hsv_upper": np.array([160, 255, 255]),
            "rgb": [250, 100, 250]
        },
        "Yellow": {
            "hsv_lower": np.array([25, 110, 120]),
            "hsv_upper": np.array([35, 255, 255]),
            "rgb": [210, 220, 80]
        },
        "Red": {
            "hsv_lower1": np.array([0, 140, 120]),
            "hsv_upper1": np.array([10, 255, 255]),
            "hsv_lower2": np.array([170, 140, 120]),
            "hsv_upper2": np.array([180, 255, 255]),
            "rgb": [250, 25, 25]
        }
    }

    def __init__(self, config_path="config.json"):
        self.config_path = config_path
        self._lock = threading.Lock()
        
        # Live states
        self.latest_crosshair_state = False
        self.latest_should_fire_state = False
        self.current_fps = 0.0
        self.last_target_data = {"found": False}
        
        # Anti-Shake & Smoothing States
        self.acc_x = 0.0
        self.acc_y = 0.0
        self.last_filtered_target = None
        self.locked_target_pos = None
        self.locked_target_time = 0.0

        # RCS Recoil Control States
        self.is_spraying = False
        self.spray_start_time = 0.0
        self.current_recoil_pitch = 0.0
        self.current_recoil_yaw = 0.0
        
        # FPS tracking
        self.frame_times = []
        self.max_frame_history = 30
        self.last_frame_time = time.time()
        
        # Morphological structuring elements
        self.close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 7))
        
        # Load configuration
        self._load_config()
        self._precompute_ray_directions()
        
        # Mouse Controller
        self.mouse = UnifiedMouseDriver(
            method=self.method,
            ip=self.ip,
            port=self.port,
            uuid=self.uuid
        )

        # Screen capture
        self.sct = None
        self.capture_thread = None
        self.running = False
        self.monitor = None

    def _load_config(self):
        try:
            with open(self.config_path) as f:
                data = json.load(f)
        except Exception:
            data = {}

        # Connection & Method
        self.method = data.get("method", "kmnet")
        self.ip = data.get("ip", "192.168.2.188")
        self.port = data.get("port", 16896)
        self.uuid = data.get("uuid", "46405c53")
        self.trigger_key = data.get("trigger_key", "k")
        self.mode = data.get("mode", "always")
        self.hotkey = data.get("hotkey", "T")

        # Color Detection
        self.color_name = data.get("target_color_name", "Purple")
        self.color_tol = data.get("target_color_tolerance", 60)
        tgt_c = data.get("target_color", [250, 100, 250])
        self.R, self.G, self.B = tgt_c[0], tgt_c[1], tgt_c[2]
        
        self.crosshair_color = tuple(data.get("crosshair_color", [0, 255, 0]))
        self.crosshair_tol = data.get("crosshair_color_tolerance", 25)
        self.require_crosshair = bool(data.get("require_crosshair", 0))

        # Target Bones & Offsets
        self.target_bone = data.get("target_bone", "Head")  # "Head", "Neck", "Shoulder", "Body", "Auto"
        self.head_offset = data.get("head_offset", 6)

        # Anti-Shake & Aim Settings
        self.aim_enabled = bool(data.get("aim_enabled", True))
        self.sensitivity = float(data.get("sensitivity", 0.35))
        self.smoothing = float(data.get("smoothing", 0.20))
        self.anti_shake_enabled = bool(data.get("anti_shake_enabled", True))
        self.deadzone = float(data.get("deadzone", 1.0))

        # Recoil Control System (RCS)
        self.rcs_enabled = bool(data.get("rcs_enabled", True))
        self.rcs_pitch = float(data.get("rcs_pitch", 2.5))
        self.rcs_yaw = float(data.get("rcs_yaw", 0.0))
        self.rcs_start_delay_ms = float(data.get("rcs_start_delay_ms", 100))

        # Ray-trace parameters
        self.trigger_zone_size = data.get("trigger_zone_size", 60)
        self.center_zone_size = data.get("center_zone_size", 3)
        self.max_ray_distance = data.get("max_ray_distance", 50)
        self.rays_per_direction = data.get("rays_per_direction", 5)
        self.ray_angle_spread = data.get("ray_angle_spread", 30)

        # Timing parameters
        self.press_release_min_ms = data.get("press_release_min_ms", 80)
        self.press_release_max_ms = data.get("press_release_max_ms", 100)
        self.delay_after_shoot_min_ms = data.get("delay_after_shoot_min_ms", 200)
        self.delay_after_shoot_max_ms = data.get("delay_after_shoot_max_ms", 200)
        self.num_threads = data.get("num_threads", 4)

    def _precompute_ray_directions(self):
        """Pre-compute ray direction vectors for faster processing"""
        angles = np.linspace(-self.ray_angle_spread, self.ray_angle_spread, self.rays_per_direction)
        
        self.up_dirs = []
        for ang_deg in angles:
            rad = np.radians(-90 + ang_deg)
            self.up_dirs.append((np.cos(rad), np.sin(rad)))
            
        self.right_dirs = []
        for ang_deg in angles:
            rad = np.radians(ang_deg)
            self.right_dirs.append((np.cos(rad), np.sin(rad)))
            
        self.left_dirs = []
        for ang_deg in angles:
            rad = np.radians(180 + ang_deg)
            self.left_dirs.append((np.cos(rad), np.sin(rad)))
        
        self.all_dirs = np.array(self.up_dirs + self.right_dirs + self.left_dirs, dtype=np.float32)

    def reload_config(self):
        """Reload configuration from file"""
        self._load_config()
        self._precompute_ray_directions()
        if hasattr(self, "mouse") and self.mouse:
            self.mouse.set_method(self.method, self.ip, self.port, self.uuid)

    def create_color_mask(self, img):
        """Creates target mask using either HSV range or RGB tolerance match"""
        if self.color_name in self.COLOR_PRESETS:
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            preset = self.COLOR_PRESETS[self.color_name]
            if self.color_name == "Red":
                m1 = cv2.inRange(hsv, preset["hsv_lower1"], preset["hsv_upper1"])
                m2 = cv2.inRange(hsv, preset["hsv_lower2"], preset["hsv_upper2"])
                return cv2.bitwise_or(m1, m2) > 0
            else:
                return cv2.inRange(hsv, preset["hsv_lower"], preset["hsv_upper"]) > 0
        else:
            B0, G0, R0 = self.B, self.G, self.R
            tol = self.color_tol
            return (
                (img[:, :, 0] >= B0 - tol) & (img[:, :, 0] <= B0 + tol) &
                (img[:, :, 1] >= G0 - tol) & (img[:, :, 1] <= G0 + tol) &
                (img[:, :, 2] >= R0 - tol) & (img[:, :, 2] <= R0 + tol)
            )

    def extract_bone_positions(self, x, y, w, h, cx, cy):
        """
        Calculates exact bone coordinates inside the player silhouette:
        - Head: Top skull center
        - Neck: Just below head
        - Left / Right / Center Shoulder: Shoulder line
        - Body / Chest: Center of torso mass
        - Auto: Dynamic closest bone to crosshair
        """
        center_x = x + w // 2
        
        # 1. Head Bone
        head_off = min(self.head_offset, max(3, int(h * 0.15)))
        head_pt = (center_x, y + head_off)
        
        # 2. Neck Bone
        neck_off = max(head_off + 2, int(h * 0.25))
        neck_pt = (center_x, y + neck_off)
        
        # 3. Shoulder Bones
        shoulder_y = y + int(h * 0.32)
        l_shoulder_pt = (x + max(1, int(w * 0.22)), shoulder_y)
        r_shoulder_pt = (x + min(w - 2, int(w * 0.78)), shoulder_y)
        c_shoulder_pt = (center_x, shoulder_y)
        
        shoulders = [l_shoulder_pt, r_shoulder_pt, c_shoulder_pt]
        closest_shoulder = min(shoulders, key=lambda p: math.hypot(p[0] - cx, p[1] - cy))
        
        # 4. Body / Chest Bone
        body_y = y + int(h * 0.48)
        body_pt = (center_x, body_y)
        
        all_bones = {
            "head": head_pt,
            "neck": neck_pt,
            "shoulder_left": l_shoulder_pt,
            "shoulder_right": r_shoulder_pt,
            "shoulder_center": c_shoulder_pt,
            "shoulder": closest_shoulder,
            "body": body_pt
        }
        
        target_mode = self.target_bone.lower()
        if "neck" in target_mode:
            target_pt = neck_pt
            target_name = "Neck"
        elif "shoulder" in target_mode:
            target_pt = closest_shoulder
            target_name = "Shoulder"
        elif "body" in target_mode or "chest" in target_mode:
            target_pt = body_pt
            target_name = "Body"
        elif "auto" in target_mode:
            candidates = [("Head", head_pt), ("Neck", neck_pt), ("Shoulder", closest_shoulder), ("Body", body_pt)]
            target_name, target_pt = min(candidates, key=lambda item: math.hypot(item[1][0] - cx, item[1][1] - cy))
        else:
            target_pt = head_pt
            target_name = "Head"
            
        return all_bones, target_pt, target_name

    def find_silhouette_targets(self, mask_bool, cx, cy):
        """
        Extracts character silhouette bounding boxes, merges fragments, 
        and calculates all bone positions with sticky hysteresis.
        """
        mask_uint8 = (mask_bool.astype(np.uint8)) * 255
        closed = cv2.morphologyEx(mask_uint8, cv2.MORPH_CLOSE, self.close_kernel)
        dilated = cv2.dilate(closed, None, iterations=2)
        
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            self.locked_target_pos = None
            return None, dilated

        boxes = []
        for c in contours:
            if cv2.contourArea(c) >= 12:
                bx, by, bw, bh = cv2.boundingRect(c)
                if bh >= 5 and bw >= 3:
                    boxes.append([bx, by, bx + bw, by + bh])
                    
        if not boxes:
            self.locked_target_pos = None
            return None, dilated

        # Merge overlapping character components
        merged = []
        for b in sorted(boxes, key=lambda x: (x[0], x[1])):
            x1, y1, x2, y2 = b
            was_merged = False
            for m in merged:
                if not (x2 + 8 < m[0] or x1 - 8 > m[2] or y2 + 8 < m[1] or y1 - 8 > m[3]):
                    m[0] = min(m[0], x1)
                    m[1] = min(m[1], y1)
                    m[2] = max(m[2], x2)
                    m[3] = max(m[3], y2)
                    was_merged = True
                    break
            if not was_merged:
                merged.append([x1, y1, x2, y2])

        # Target Stickiness / Lock Hysteresis
        now = time.time()
        has_lock = (self.locked_target_pos is not None and (now - self.locked_target_time) < 0.35)
        
        def score_box(box):
            bx = (box[0] + box[2]) // 2
            by = (box[1] + box[3]) // 2
            raw_dist = math.hypot(bx - cx, by - cy)
            if has_lock:
                dist_to_lock = math.hypot(bx - self.locked_target_pos[0], by - self.locked_target_pos[1])
                if dist_to_lock < 35:
                    return raw_dist - 30.0
            return raw_dist

        best = min(merged, key=score_box)
        x = best[0]
        y = best[1]
        w = max(4, best[2] - best[0])
        h = max(6, best[3] - best[1])

        self.locked_target_pos = (x + w // 2, y + h // 2)
        self.locked_target_time = now

        bones, target_pt, target_name = self.extract_bone_positions(x, y, w, h, cx, cy)
        
        target_info = {
            "found": True,
            "box": (x, y, w, h),
            "bones": bones,
            "target_pt": target_pt,
            "target_name": target_name,
            "raw_target": target_pt
        }
        return target_info, dilated

    def apply_anti_shake(self, raw_target_pt):
        """
        Anti-Shake filter using Adaptive Exponential Moving Average (EMA).
        Dampens 1-2px shimmer oscillations when holding on target.
        """
        raw_x, raw_y = raw_target_pt
        if not self.anti_shake_enabled or self.last_filtered_target is None:
            self.last_filtered_target = (float(raw_x), float(raw_y))
            return int(round(raw_x)), int(round(raw_y))

        prev_x, prev_y = self.last_filtered_target
        dist = math.hypot(raw_x - prev_x, raw_y - prev_y)
        
        if dist < 2.5:
            filt_x = 0.75 * prev_x + 0.25 * raw_x
            filt_y = 0.75 * prev_y + 0.25 * raw_y
        elif dist < 8.0:
            filt_x = 0.45 * prev_x + 0.55 * raw_x
            filt_y = 0.45 * prev_y + 0.55 * raw_y
        else:
            filt_x = float(raw_x)
            filt_y = float(raw_y)

        self.last_filtered_target = (filt_x, filt_y)
        return int(round(filt_x)), int(round(filt_y))

    def calculate_aim_step(self, cx, cy, target_x, target_y):
        """
        Calculates smooth sub-pixel aim step with deadzone and sigmoid curve.
        """
        dx = target_x - cx
        dy = target_y - cy
        dist = math.hypot(dx, dy)
        
        if dist <= max(0.5, self.deadzone):
            return 0.0, 0.0

        sens_factor = 1.074376 * (max(0.01, self.sensitivity) ** -0.99368)
        smooth = max(0.01, min(1.0, self.smoothing))
        norm_dist = min(dist / 30.0, 1.0)
        speed = 1.0 / (1.0 + math.exp(-6.0 * (norm_dist - 0.4)))
        
        step_x = (dx / sens_factor) * (1.0 - smooth) * (0.6 + 0.4 * speed)
        step_y = (dy / sens_factor) * (1.0 - smooth) * (0.6 + 0.4 * speed)
        
        return step_x, step_y

    def calculate_rcs_step(self, now):
        """
        Calculates dynamic recoil pull-down and yaw compensation during spray.
        """
        if not self.rcs_enabled or not self.is_spraying:
            self.current_recoil_pitch = 0.0
            self.current_recoil_yaw = 0.0
            return 0.0, 0.0

        spray_time_ms = (now - self.spray_start_time) * 1000.0
        if spray_time_ms < self.rcs_start_delay_ms:
            return 0.0, 0.0

        bullet_idx = int((spray_time_ms - self.rcs_start_delay_ms) / 100.0) + 1
        pitch_pull = min(self.rcs_pitch * 1.8, self.rcs_pitch * (1.0 + 0.15 * min(bullet_idx, 8)))
        yaw_pull = self.rcs_yaw * (0.5 if bullet_idx % 2 == 0 else -0.5)
        
        self.current_recoil_pitch = pitch_pull
        self.current_recoil_yaw = yaw_pull
        
        return yaw_pull, pitch_pull

    def start_spray(self):
        now = time.time()
        self.is_spraying = True
        self.spray_start_time = now

    def stop_spray(self):
        self.is_spraying = False
        self.current_recoil_pitch = 0.0
        self.current_recoil_yaw = 0.0

    def analyze_image(self, img, visualize=False):
        """
        Full frame analysis: Multi-Bone detection, Anti-shake, Ray-tracing & RCS.
        """
        if img is None or img.size == 0:
            return None, False, {"up": False, "right": False, "left": False, "center": False, "crosshair": False, "fire": False}

        if img.shape[2] == 4:
            img = img[:, :, :3]

        now = time.time()
        self.frame_times.append(now - self.last_frame_time)
        self.last_frame_time = now
        if len(self.frame_times) > self.max_frame_history:
            self.frame_times.pop(0)
        if self.frame_times:
            avg_ft = sum(self.frame_times) / len(self.frame_times)
            with self._lock:
                self.current_fps = 1.0 / avg_ft if avg_ft > 0 else 0.0

        h, w = img.shape[:2]
        cx, cy = w // 2, h // 2

        # 1. Color Masking
        tgt = self.create_color_mask(img)
        
        # 2. Ray-tracing & Center hit check
        y_start = max(0, cy - self.center_zone_size)
        y_end = min(h, cy + self.center_zone_size + 1)
        x_start = max(0, cx - self.center_zone_size)
        x_end = min(w, cx + self.center_zone_size + 1)
        center_hit = np.any(tgt[y_start:y_end, x_start:x_end])

        # Crosshair color check
        ch_hit = False
        if 0 <= cy < h and 0 <= cx < w:
            pixel = img[cy, cx]
            B0, G0, R0 = self.crosshair_color
            tol = self.crosshair_tol
            ch_hit = (
                (pixel[0] >= B0 - tol) and (pixel[0] <= B0 + tol) and
                (pixel[1] >= G0 - tol) and (pixel[1] <= G0 + tol) and
                (pixel[2] >= R0 - tol) and (pixel[2] <= R0 + tol)
            )

        with self._lock:
            self.latest_crosshair_state = ch_hit

        # Ray Tracing
        ray_results = trace_rays_optimized(tgt, cx, cy, self.all_dirs, self.max_ray_distance)
        up_rays = ray_results[:len(self.up_dirs)]
        right_rays = ray_results[len(self.up_dirs):len(self.up_dirs) + len(self.right_dirs)]
        left_rays = ray_results[len(self.up_dirs) + len(self.right_dirs):]

        up_hit = np.any(up_rays)
        right_hit = np.any(right_rays)
        left_hit = np.any(left_rays)
        
        # 3. Multi-Bone & Silhouette Detection
        target_info, dilated_mask = self.find_silhouette_targets(tgt, cx, cy)
        
        target_found = target_info is not None
        target_pt = (cx, cy)
        active_target_name = self.target_bone
        
        if target_found:
            raw_pt = target_info["target_pt"]
            filt_x, filt_y = self.apply_anti_shake(raw_pt)
            target_pt = (filt_x, filt_y)
            target_info["target_pt"] = target_pt
            active_target_name = target_info["target_name"]
            
            bx, by, bw, bh = target_info["box"]
            is_on_bone = (abs(target_pt[0] - cx) <= max(3, bw // 3) and abs(target_pt[1] - cy) <= max(3, bh // 4))
        else:
            self.last_filtered_target = None
            is_on_bone = False

        # Fire Condition
        fire = center_hit or is_on_bone or (up_hit and right_hit and left_hit)
        
        with self._lock:
            self.latest_should_fire_state = fire
            self.last_target_data = target_info if target_found else {"found": False}

        results = {
            "up": up_hit,
            "right": right_hit,
            "left": left_hit,
            "center": center_hit,
            "crosshair": ch_hit,
            "fire": fire,
            "target_found": target_found,
            "target_bone": active_target_name,
            "target_pt": target_pt
        }

        # Visualization
        if visualize:
            vis_img = img.copy()
            
            # Draw Ray traces
            all_directions = self.up_dirs + self.right_dirs + self.left_dirs
            for i, (dx_d, dy_d) in enumerate(all_directions):
                hit = ray_results[i]
                x2 = int(cx + dx_d * self.max_ray_distance)
                y2 = int(cy + dy_d * self.max_ray_distance)
                col = (0, 255, 0) if hit else (70, 70, 70)
                cv2.line(vis_img, (cx, cy), (x2, y2), col, 1)

            # Draw Target Mask overlay
            mask_vis = vis_img.copy()
            mask_vis[tgt] = (255, 0, 255)
            cv2.addWeighted(vis_img, 0.75, mask_vis, 0.25, 0, vis_img)

            # Draw Bones & Bounding Box if target detected
            if target_found:
                bx, by, bw, bh = target_info["box"]
                # Bounding box
                cv2.rectangle(vis_img, (bx, by), (bx + bw, by + bh), (255, 200, 0), 1)
                
                bones = target_info["bones"]
                # Head: Red
                cv2.circle(vis_img, bones["head"], 3, (0, 0, 255), -1)
                # Neck: Yellow
                cv2.circle(vis_img, bones["neck"], 3, (0, 255, 255), -1)
                # Shoulders: Orange
                cv2.circle(vis_img, bones["shoulder_left"], 3, (0, 165, 255), -1)
                cv2.circle(vis_img, bones["shoulder_right"], 3, (0, 165, 255), -1)
                cv2.circle(vis_img, bones["shoulder_center"], 2, (0, 165, 255), -1)
                # Body: Blue/Cyan
                cv2.circle(vis_img, bones["body"], 3, (255, 255, 0), -1)
                
                # Active Target Highlight Marker (Green crosshair over target bone)
                tx, ty = target_pt
                cv2.drawMarker(vis_img, (tx, ty), (0, 255, 0), cv2.MARKER_CROSS, 10, 2)
                cv2.putText(vis_img, f"[{active_target_name}]", (bx, max(12, by - 4)), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)

            # Draw Deadzone Circle
            dz_radius = max(1, int(round(self.deadzone)))
            cv2.circle(vis_img, (cx, cy), dz_radius, (200, 200, 200), 1)

            # Draw Center Crosshair
            cv2.line(vis_img, (cx - 8, cy), (cx + 8, cy), (255, 255, 255), 1)
            cv2.line(vis_img, (cx, cy - 8), (cx, cy + 8), (255, 255, 255), 1)
            
            # RCS Indicator on bottom left of preview
            if self.rcs_enabled and self.is_spraying:
                cv2.putText(vis_img, f"RCS PULL: -{self.current_recoil_pitch:.1f}px", (8, h - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)

            return vis_img, fire, results

        return None, fire, results

    def _capture_thread_func(self):
        self.sct = mss.mss()
        while self.running:
            try:
                screenshot = self.sct.grab(self.monitor)
                img = np.array(screenshot)
                self.analyze_image(img)
                time.sleep(0.001)
            except Exception:
                time.sleep(0.05)

    def start_capture(self):
        if self.running:
            return
        with mss.mss() as sct:
            mon = sct.monitors[1]
            size = self.trigger_zone_size * 2
            cx, cy = mon["width"] // 2, mon["height"] // 2
            self.monitor = {
                "left": cx - size // 2,
                "top": cy - size // 2,
                "width": size,
                "height": size
            }
        self.running = True
        self.capture_thread = threading.Thread(target=self._capture_thread_func, daemon=True)
        self.capture_thread.start()

    def stop_capture(self):
        self.running = False
        if self.capture_thread and self.capture_thread.is_alive():
            self.capture_thread.join(timeout=1.0)
        self.capture_thread = None

    def get_crosshair_state(self):
        with self._lock:
            return self.latest_crosshair_state

    def get_should_fire_state(self):
        with self._lock:
            return self.latest_should_fire_state

    def get_target_data(self):
        with self._lock:
            return self.last_target_data.copy()

    def get_fps(self):
        with self._lock:
            return self.current_fps

    def cleanup(self):
        self.stop_capture()
        if hasattr(self, "mouse") and self.mouse:
            self.mouse.close()
        if self.sct:
            self.sct.close()
            self.sct = None
