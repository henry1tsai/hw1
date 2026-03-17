"""
互補濾波器模組 (filter.py)
負責融合加速度計與陀螺儀的數據，消除高頻雜訊與低頻漂移，
計算出穩定且精確的 Roll (翻滾角)、Pitch (俯仰角) 與 Yaw (偏航角)。
"""
import math
import time

class ComplementaryFilter:
    """
    互補濾波器核心類別。
    短期內信任陀螺儀的動態反應，長期則依靠加速度計的重力基準來校正漂移。
    """

    def __init__(self, alpha=0.98):
        """
        初始化濾波器參數與角度狀態。
        
        :param alpha: 互補濾波器的權重係數。預設 0.98 代表高度信任陀螺儀的積分，
                      僅用 2% 的權重讓加速度計把角度慢慢拉回正確的水平面。
        """
        self.alpha = alpha
        
        # 當前角度狀態 (單位：度)
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        
        # 時間追蹤，用於計算 dt (積分時間差)
        self.last_time = None

    def update(self, corrected_data):
        """
        傳入校正後的 6 軸數據，更新並計算最新的姿態角度。
        
        :param corrected_data: Tuple (ax, ay, az, gx, gy, gz) - 校正後的物理量 (g, °/s)
        :return: Tuple (roll, pitch, yaw) - 更新後的角度 (度)
        """
        ax, ay, az, gx, gy, gz = corrected_data
        
        current_time = time.time()
        
        # 處理第一次呼叫的情況 (初始化角度與時間)
        if self.last_time is None:
            self.last_time = current_time
            # 初始角度完全由加速度計決定，避免從 0 開始緩慢收斂的延遲
            self.roll = self._calculate_accel_roll(ay, az)
            self.pitch = self._calculate_accel_pitch(ax, ay, az)
            return (self.roll, self.pitch, self.yaw)
            
        # 計算時間差 dt (秒)
        dt = current_time - self.last_time
        self.last_time = current_time
        
        # 1. 透過 atan2 計算加速度計得出的瞬間角度 (Accel Angle)
        accel_roll = self._calculate_accel_roll(ay, az)
        accel_pitch = self._calculate_accel_pitch(ax, ay, az)
        
        # 2. 互補濾波器公式融合 (Complementary Filter)
        # 公式: angle = alpha * (angle + gyro * dt) + (1 - alpha) * accel_angle
        self.roll = self.alpha * (self.roll + gx * dt) + (1.0 - self.alpha) * accel_roll
        self.pitch = self.alpha * (self.pitch + gy * dt) + (1.0 - self.alpha) * accel_pitch
        
        # 3. Yaw 偏航角單純依靠陀螺儀積分 (因缺乏磁力計，預期會隨時間產生漂移)
        self.yaw = self.yaw + gz * dt
        
        return (self.roll, self.pitch, self.yaw)

    def _calculate_accel_roll(self, ay, az):
        """
        從加速度計的 Y 與 Z 軸計算 Roll (翻滾角)。
        """
        return math.degrees(math.atan2(ay, az))

    def _calculate_accel_pitch(self, ax, ay, az):
        """
        從加速度計的 X, Y, Z 軸計算 Pitch (俯仰角)。
        使用歐拉角標準的負號與平方和公式。
        """
        return math.degrees(math.atan2(-ax, math.sqrt(ay**2 + az**2)))

if __name__ == "__main__":
    import sys
    # 假設這三個檔案都在 src 目錄下
    from mpu6500 import MPU6500
    from calibration import SensorCalibrator

    print("啟動感測器融合測試 (MPU6500 -> Calibration -> Filter)...")
    
    with MPU6500(mode='polling') as sensor:
        calibrator = SensorCalibrator(sensor)
        
        # 嘗試載入先前的校正檔，若沒有則現場校正
        if not calibrator.load_calibration():
            calibrator.run_calibration()
            
        # 初始化互補濾波器
        comp_filter = ComplementaryFilter(alpha=0.98)
        
        print("\n開始輸出角度... 請按 Ctrl+C 結束。")
        try:
            while True:
                # 步驟 1: 讀取原始數據
                raw_data = sensor.read_physical_data()
                
                # 步驟 2: 套用校正 (消除零偏誤差)
                corrected_data = calibrator.apply_bias(raw_data)
                
                # 步驟 3: 互補濾波器計算平滑角度
                roll, pitch, yaw = comp_filter.update(corrected_data)
                
                sys.stdout.write(
                    f"\rAngles: Roll={roll:>7.2f}° | Pitch={pitch:>7.2f}° | Yaw={yaw:>7.2f}°      "
                )
                sys.stdout.flush()
                time.sleep(0.05)  # 20Hz 更新率
                
        except KeyboardInterrupt:
            print("\n\n測試結束。")
