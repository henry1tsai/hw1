"""
Main Application (main.py)
"""
import os
import csv
import sys
import time
from datetime import datetime
from typing import List, Dict, Any

from mpu6500 import MPU6500
from calibration import SensorCalibrator
from filter import ComplementaryFilter
from visualizer import AirplaneVisualizer
from audio import AudioAnnouncer

DATA_DIR: str = "data"

COLLECTION_STEPS: List[Dict[str, Any]] = [
    {"duration": 5.0, "instruction": "Step 1: Place sensor flat on table. Hold still."},
    {"duration": 5.0, "instruction": "Step 2: Slowly tilt forward (pitch)."},
    {"duration": 5.0, "instruction": "Step 3: Slowly tilt sideways (roll)."},
    {"duration": 3.0, "instruction": "Step 4: Shake the sensor quickly."},
    {"duration": 5.0, "instruction": "Step 5: Rotate sensor slowly in place."},
    {"duration": 3.0, "instruction": "Step 6: Tap the table near the sensor."},
    {"duration": 5.0, "instruction": "Step 7: Return sensor flat. Hold still."}
]

CSV_HEADERS: List[str] = [
    "Time(HH:MM:SS.fff)", "Accel_X(g)", "Accel_Y(g)", "Accel_Z(g)", 
    "Gyro_X(deg/s)", "Gyro_Y(deg/s)", "Gyro_Z(deg/s)", 
    "Roll(deg)", "Pitch(deg)", "Yaw(deg)", "Motion_State"
]

class EdgeAISensorSystem:
    def __init__(self) -> None:
        if not os.path.exists(DATA_DIR):
            os.makedirs(DATA_DIR)
        self.comp_filter = ComplementaryFilter(alpha=0.98)
        self.visualizer = AirplaneVisualizer()
        self.audio = AudioAnnouncer()

    def _determine_motion_state(self, gx: float, gy: float, gz: float) -> str:
        THRESHOLD = 15.0
        if abs(gx) < THRESHOLD and abs(gy) < THRESHOLD and abs(gz) < THRESHOLD:
            return "Stationary"
        max_rot = max(abs(gx), abs(gy), abs(gz))
        if max_rot == abs(gx):
            return "Roll"
        elif max_rot == abs(gy):
            return "Pitch"
        else:
            return "Yaw"

    def _log_data(self, writer: Any, raw_data: tuple, roll: float, pitch: float, yaw: float, state: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        row = [timestamp] + [f"{v:.4f}" for v in raw_data] + \
              [f"{roll:.2f}", f"{pitch:.2f}", f"{yaw:.2f}", state]
        writer.writerow(row)

    def run_system(self) -> None:
        print("\n" + "="*60)
        print("🚀 Edge AI System (請點擊 3D 視窗後，按 'M' 鍵切換模式)")
        print("="*60)

        self.audio.start()
        current_mode = 'polling'

        is_first_launch = True

        try:
            while True:
                phase = '7_STEP'
                step_idx = 0
                
                filename = f"sensor_log_{current_mode}.csv"
                filepath = os.path.join(DATA_DIR, filename)
                
                print(f"\n⚡ 進入 [{current_mode.upper()}] 模式，重啟 7 步驟測試 (存至 {filename})")
                
                with open(filepath, mode='w', newline='') as csv_file:
                    csv_writer = csv.writer(csv_file)
                    csv_writer.writerow(CSV_HEADERS)

                    with MPU6500(mode=current_mode) as sensor:
                        calibrator = SensorCalibrator(sensor)
                        if is_first_launch:
                            print("\n[系統初始化] 首次啟動，強制執行感測器校正 (忽略舊檔)...")
                            calibrator.run_calibration()
                            is_first_launch = False  # 校正完就把旗標放下
                        else:
                            if not calibrator.load_calibration():
                                calibrator.run_calibration()
                        
                        step_start_time = time.time()
                        
                        while True:
                            elapsed = time.time() - step_start_time
                            
                            if phase == '7_STEP':
                                current_duration = COLLECTION_STEPS[step_idx]["duration"]
                                if elapsed >= current_duration:
                                    step_idx += 1
                                    if step_idx >= len(COLLECTION_STEPS):
                                        phase = 'FREE_RUN'
                                        print("\n\n🎉 測量完成！資料已存檔。進入 Free Run。")
                                    else:
                                        step_start_time = time.time()
                                        elapsed = 0.0
                                        current_duration = COLLECTION_STEPS[step_idx]["duration"]

                            raw_data = sensor.read_physical_data()
                            c_data = calibrator.apply_bias(raw_data)
                            raw_roll, raw_pitch, raw_yaw = self.comp_filter.update(c_data)
                            
                            # 座標軸映射
                            mapped_roll = -raw_pitch   
                            mapped_pitch = raw_roll  
                            mapped_yaw = raw_yaw
                            
                            mapped_gx = c_data[4]
                            mapped_gy = c_data[3]
                            mapped_gz = c_data[5]

                            motion_state = self._determine_motion_state(mapped_gx, mapped_gy, mapped_gz)
                            
                            # 👇 更新語音：傳入 6 個參數 (角度 x2 + 加速度 x3 + 狀態)
                            self.audio.process_sensor_state(mapped_roll, mapped_pitch, c_data[0], c_data[1], c_data[2], motion_state)
                            
                            if phase == '7_STEP':
                                self._log_data(csv_writer, raw_data, mapped_roll, mapped_pitch, mapped_yaw, motion_state)
                            
                            # 傳遞 Audio 給 3D 畫面並擷取按鍵
                            action = self.visualizer.update(mapped_roll, mapped_pitch, mapped_yaw, self.audio.latest_message)
                            
                            if action == "QUIT":
                                return
                            elif action == "TOGGLE_MODE":
                                current_mode = 'interrupt' if current_mode == 'polling' else 'polling'
                                break  # 觸發重新啟動
                                
                            mode_tag = f"[{current_mode[:3].upper()}]"
                            
                            # \033[K 是用來清除整行殘影的 ANSI 控制碼
                            if phase == '7_STEP':
                                instruction = COLLECTION_STEPS[step_idx]["instruction"]
                                print(
                                    f"\r{mode_tag} ⏳ {current_duration - elapsed:>4.1f}s | "
                                    f"任務: {instruction[:15]}... | 狀態: {motion_state:<10} \033[K", 
                                    end="", flush=True
                                )
                            else:
                                print(
                                    f"\r{mode_tag} 🟢 Free Run | R:{mapped_roll:>5.1f}° P:{mapped_pitch:>5.1f}° Y:{mapped_yaw:>5.1f}° | Audio: {self.audio.latest_message:<15} \033[K", 
                                    end="", flush=True
                                )
                            sys.stdout.flush()

        except KeyboardInterrupt:
            print("\n[使用者中斷] 程式結束。")
        except Exception as e:
            print(f"\n\n[系統錯誤] {e}")
        finally:
            self.visualizer.close()
            self.audio.stop()
            print("\n" + "="*60)
            print("🛑 系統已安全關閉。")
            print("="*60)

if __name__ == "__main__":
    app = EdgeAISensorSystem()
    app.run_system()