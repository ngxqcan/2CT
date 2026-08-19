#!/usr/bin/env python3
# debug_viewer.py - 500x500 Multi-Bone & RCS Visual Debugger for 2CT

import cv2
import numpy as np
import time
import mss
from shared_module import TriggerBotCore

def main():
    print("==================================================")
    print(" 2CT Multi-Bone, Anti-Shake & RCS Debug Viewer")
    print(" Window Size: 500x500")
    print(" Press ESC in the preview window to exit")
    print("==================================================")
    
    core = TriggerBotCore()
    size = core.trigger_zone_size * 2
    
    # 500x500 Window configurations
    WIN_SIZE = (500, 500)
    cv2.namedWindow("2CT Visual Detection", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("2CT Visual Detection", WIN_SIZE[0], WIN_SIZE[1])
    
    stats_height = 500
    stats_width = 500
    stats_window = np.zeros((stats_height, stats_width, 3), dtype=np.uint8)
    cv2.namedWindow("2CT Telemetry & Stats", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("2CT Telemetry & Stats", stats_width, stats_height)
    
    fps_values = []
    max_fps_history = 30
    
    with mss.mss() as sct:
        mon = sct.monitors[1]
        cx, cy = mon["width"] // 2, mon["height"] // 2
        
        monitor = {
            "left": cx - size // 2,
            "top": cy - size // 2,
            "width": size,
            "height": size
        }
        
        while True:
            start_time = time.time()
            screenshot = sct.grab(monitor)
            img = np.array(screenshot)
            
            # Full visualization analysis
            vis_img, should_fire, results = core.analyze_image(img, visualize=True)
            
            # Boundary rectangle
            border_color = (0, 255, 0) if should_fire else (80, 80, 80)
            border_thickness = 3 if should_fire else 1
            cv2.rectangle(vis_img, (0, 0), (size - 1, size - 1), border_color, border_thickness)
            
            # Scale visual canvas smoothly up to exactly 500x500
            vis_500 = cv2.resize(vis_img, WIN_SIZE, interpolation=cv2.INTER_LINEAR)
            
            # FPS Calculation
            frame_time = time.time() - start_time
            current_fps = 1.0 / frame_time if frame_time > 0 else 0.0
            fps_values.append(current_fps)
            if len(fps_values) > max_fps_history:
                fps_values.pop(0)
            avg_fps = sum(fps_values) / len(fps_values) if fps_values else 0.0
            
            # Render 500x500 Stats Window
            stats_window.fill(16)
            
            # Draw Stats header background
            cv2.rectangle(stats_window, (0, 0), (500, 40), (35, 35, 35), -1)
            cv2.putText(stats_window, "2CT ADVANCED TELEMETRY (500x500)", (15, 26),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 200), 2)
            
            target_found = results.get("target_found", False)
            active_bone = results.get("target_bone", core.target_bone)
            target_pt = results.get("target_pt", (size//2, size//2))
            
            info_text = [
                f"FPS: {avg_fps:.1f}  |  Frame Time: {frame_time * 1000.0:.1f} ms",
                "",
                "--- Multi-Bone Target Tracking ---",
                f"Target Detected: {"[LOCKED]" if target_found else "[SEARCHING]"}",
                f"Active Bone Mode: {active_bone}",
                f"Target Coordinates: {target_pt}",
                f"Head Offset: {core.head_offset} px",
                "",
                "--- Anti-Shake Stabilization (EMA) ---",
                f"Anti-Shake Engine: {"ENABLED (Zero Jitter)" if core.anti_shake_enabled else "DISABLED"}",
                f"Micro-Deadzone: {core.deadzone:.1f} px",
                f"Smoothing Factor: {core.smoothing:.2f}",
                f"In-Game Sensitivity: {core.sensitivity:.2f}",
                "",
                "--- Recoil Control System (RCS) ---",
                f"RCS Engine: {"ACTIVE (Compensating)" if core.rcs_enabled else "DISABLED"}",
                f"Vertical Pitch Pull: {core.rcs_pitch:.1f} px",
                f"Horizontal Yaw Sway: {core.rcs_yaw:.1f} px",
                f"RCS Start Delay: {core.rcs_start_delay_ms:.0f} ms",
                "",
                "--- Triggerbot & Ray Telemetry ---",
                f"Rays (Up / Right / Left): {"HIT" if results["up"] else "-"} / {"HIT" if results["right"] else "-"} / {"HIT" if results["left"] else "-"}",
                f"Center Hit: {"YES" if results["center"] else "NO"}",
                f"Crosshair Match: {"YES" if results["crosshair"] else "NO"}",
                f"TRIGGER STATUS: {">>> FIRE <<<" if should_fire else "STANDBY"}"
            ]
            
            y = 65
            for line in info_text:
                if line.startswith("---"):
                    cv2.putText(stats_window, line, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 220, 255), 1)
                elif ">>> FIRE <<<" in line:
                    cv2.putText(stats_window, line, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
                elif "[LOCKED]" in line:
                    cv2.putText(stats_window, line, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 0), 1)
                else:
                    cv2.putText(stats_window, line, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (220, 220, 220), 1)
                y += 20 if line else 8

            # Overlay HUD on 500x500 visual preview
            cv2.putText(vis_500, "500x500 Visual HUD", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
            cv2.putText(vis_500, "Bones: [Red] Head | [Ylw] Neck | [Org] Shldr | [Blu] Body", (10, 485), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.40, (255, 255, 255), 1)

            cv2.imshow("2CT Visual Detection", vis_500)
            cv2.imshow("2CT Telemetry & Stats", stats_window)
            
            key = cv2.waitKey(1) & 0xFF
            if key == 27:  # ESC
                break
                
    cv2.destroyAllWindows()
    print("Debug Viewer closed cleanly.")

if __name__ == "__main__":
    main()
