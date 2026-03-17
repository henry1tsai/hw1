"""
MPU-6500 Calibration Module (calibration.py)

負責收集靜止狀態下的感測器數據，計算偏差值 (Bias)，並將結果儲存/讀取至 YAML 檔案中。
"""
import os
import time
from typing import Any, Dict, Optional, Tuple

import yaml

CALIBRATION_FILE: str = "calibration.yaml"
TARGET_SAMPLES: int = 200
SAMPLE_DELAY: float = 0.02

GRAVITY_REFERENCE: float = 1.0
TARGET_ZERO: float = 0.0

# 放寬晃動偵測閾值，避免環境微震動導致無限重試
MOTION_THRESHOLD_ACCEL: float = 0.25
MOTION_THRESHOLD_GYRO: float = 15.0


class SensorCalibrator:
    """
    感測器校正核心類別。
    提供收集數據、計算偏差 (Bias)、以及存取 calibration.yaml 的功能。
    """

    def __init__(self, sensor_instance: Any, file_path: str = CALIBRATION_FILE) -> None:
        """
        初始化校正器並預設偏差值為 0。
        
        :param sensor_instance: 已初始化的 MPU6500 物件，用於讀取感測器數值。
        :param file_path: 儲存校正數據的 YAML 檔案路徑。
        """
        self.sensor: Any = sensor_instance
        self.file_path: str = file_path
        self.accel_bias: Dict[str, float] = {'x': 0.0, 'y': 0.0, 'z': 0.0}
        self.gyro_bias: Dict[str, float] = {'x': 0.0, 'y': 0.0, 'z': 0.0}

    def _detect_motion(
        self, 
        current_sample: Tuple[float, float, float, float, float, float], 
        reference_sample: Optional[Tuple[float, float, float, float, float, float]]
    ) -> bool:
        """
        檢查最新讀取的數值是否與參考數值差異過大，以判定是否發生晃動。
        
        :param current_sample: 當前取樣 Tuple (ax, ay, az, gx, gy, gz)
        :param reference_sample: 基準取樣 Tuple (ax, ay, az, gx, gy, gz)
        :return: True 代表偵測到晃動，False 代表靜止。
        """
        if reference_sample is None:
            return False

        for i in range(3):
            if abs(current_sample[i] - reference_sample[i]) > MOTION_THRESHOLD_ACCEL:
                return True
                
        for i in range(3, 6):
            if abs(current_sample[i] - reference_sample[i]) > MOTION_THRESHOLD_GYRO:
                return True

        return False

    def run_calibration(self) -> None:
        """
        執行靜態數據收集與平均計算。
        若過程中偵測到晃動，將清空數據緩衝區並要求使用者重新保持靜止。
        計算完成後，會自動寫入 YAML 檔案。
        """
        print("開始感測器校正，請將感測器平放於桌面並保持靜止...")
        
        samples_collected: int = 0
        accel_sums: list[float] = [0.0, 0.0, 0.0]
        gyro_sums: list[float] = [0.0, 0.0, 0.0]
        reference_sample: Optional[Tuple[float, float, float, float, float, float]] = None

        while samples_collected < TARGET_SAMPLES:
            try:
                data = self.sensor.read_physical_data()
                
                if reference_sample is None:
                    reference_sample = data

                if self._detect_motion(data, reference_sample):
                    print("\n[警告] 偵測到感測器移動！校正數據作廢，請保持靜止，3 秒後重新開始...")
                    time.sleep(3)
                    
                    samples_collected = 0
                    accel_sums = [0.0, 0.0, 0.0]
                    gyro_sums = [0.0, 0.0, 0.0]
                    reference_sample = None
                    continue

                for i in range(3):
                    accel_sums[i] += data[i]
                    gyro_sums[i] += data[i + 3]

                samples_collected += 1
                
                if samples_collected % 20 == 0:
                    print(f"校正進度: {samples_collected}/{TARGET_SAMPLES}")
                    
                time.sleep(SAMPLE_DELAY)

            except Exception as e:
                print(f"讀取資料發生錯誤: {e}")
                time.sleep(1)

        avg_accel = [s / TARGET_SAMPLES for s in accel_sums]
        avg_gyro = [s / TARGET_SAMPLES for s in gyro_sums]

        """
        計算 Bias (偏差值):
        加速度 Z 軸的偏差 = 讀取平均值 - 1.0g (靜止時受重力影響)。
        其餘軸的理想靜止值皆為 0.0。
        """
        self.accel_bias['x'] = avg_accel[0] - TARGET_ZERO
        self.accel_bias['y'] = avg_accel[1] - TARGET_ZERO
        self.accel_bias['z'] = avg_accel[2] - GRAVITY_REFERENCE

        self.gyro_bias['x'] = avg_gyro[0] - TARGET_ZERO
        self.gyro_bias['y'] = avg_gyro[1] - TARGET_ZERO
        self.gyro_bias['z'] = avg_gyro[2] - TARGET_ZERO

        print("\n校正完成！")
        self.save_calibration()

    def save_calibration(self) -> None:
        """
        將計算出的 accel_bias 與 gyro_bias 序列化並儲存為 YAML 檔案。
        """
        data = {
            'accel_bias': self.accel_bias,
            'gyro_bias': self.gyro_bias
        }
        with open(self.file_path, 'w') as f:
            yaml.dump(data, f, default_flow_style=False)
        print(f"校正參數已成功儲存至 {self.file_path}")

    def load_calibration(self) -> bool:
        """
        從 YAML 檔案讀取並套用校正參數。
        
        :return: 讀取成功回傳 True，檔案不存在或解析失敗回傳 False。
        """
        if not os.path.exists(self.file_path):
            return False

        try:
            with open(self.file_path, 'r') as f:
                data = yaml.safe_load(f)
                self.accel_bias = data.get('accel_bias', self.accel_bias)
                self.gyro_bias = data.get('gyro_bias', self.gyro_bias)
            print(f"成功載入校正參數: {self.file_path}")
            return True
        except Exception as e:
            print(f"讀取校正檔案失敗: {e}")
            return False

    def apply_bias(
        self, 
        raw_data: Tuple[float, float, float, float, float, float]
    ) -> Tuple[float, float, float, float, float, float]:
        """
        套用校正參數，扣除原始數據中的偏差 (corrected = raw - bias)。
        
        :param raw_data: 原始數據 Tuple (ax, ay, az, gx, gy, gz)
        :return: 校正後數據 Tuple (c_ax, c_ay, c_az, c_gx, c_gy, c_gz)
        """
        c_ax = raw_data[0] - self.accel_bias['x']
        c_ay = raw_data[1] - self.accel_bias['y']
        c_az = raw_data[2] - self.accel_bias['z']
        
        c_gx = raw_data[3] - self.gyro_bias['x']
        c_gy = raw_data[4] - self.gyro_bias['y']
        c_gz = raw_data[5] - self.gyro_bias['z']

        return (c_ax, c_ay, c_az, c_gx, c_gy, c_gz)


if __name__ == "__main__":
    from mpu6500 import MPU6500
    
    with MPU6500(mode='polling') as sensor:
        calibrator = SensorCalibrator(sensor)
        calibrator.run_calibration()
        
        print("\n--- 驗證校正結果 ---")
        for _ in range(5):
            raw = sensor.read_physical_data()
            corrected = calibrator.apply_bias(raw)
            print(f"校正後 Accel: ({corrected[0]:.3f}, {corrected[1]:.3f}, {corrected[2]:.3f}) g")
            print(f"校正後 Gyro : ({corrected[3]:.3f}, {corrected[4]:.3f}, {corrected[5]:.3f}) °/s")
            time.sleep(0.5)