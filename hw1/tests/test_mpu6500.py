import sys
from unittest.mock import MagicMock, patch
import pytest

"""
[硬體依賴模擬]
在載入我們的 mpu6500 模組前，先替換掉系統中的硬體專屬套件。
這樣就可以在一般的 Windows/Mac 電腦上跑測試，而不會噴出 ModuleNotFoundError。
"""
mock_smbus2 = MagicMock()
mock_gpio = MagicMock()
sys.modules['smbus2'] = mock_smbus2
sys.modules['Jetson'] = MagicMock()
sys.modules['Jetson.GPIO'] = mock_gpio

# 現在載入才不會因為找不到真實的 I2C/GPIO 報錯
from src.mpu6500 import MPU6500, ACCEL_SCALE, GYRO_SCALE


class TestMPU6500:
    """
    MPU6500 驅動模組的單元測試類別
    """

    def test_bytes_to_signed_int(self):
        """
        測試二補數(2's complement)轉換邏輯是否正確
        """
        sensor = MPU6500()
        
        # 測試正數: 0x0001 = 1
        assert sensor._bytes_to_signed_int(0x00, 0x01) == 1
        # 測試最大正數: 0x7FFF = 32767
        assert sensor._bytes_to_signed_int(0x7F, 0xFF) == 32767
        # 測試負數 (二補數): 0xFFFF = -1
        assert sensor._bytes_to_signed_int(0xFF, 0xFF) == -1
        # 測試最小負數: 0x8000 = -32768
        assert sensor._bytes_to_signed_int(0x80, 0x00) == -32768

    @patch('src.mpu6500.SMBus')
    def test_context_manager_polling_mode(self, mock_smbus_class):
        """
        測試 Polling 模式下的資源開啟與關閉 (Context Manager)
        """
        mock_bus_instance = MagicMock()
        mock_smbus_class.return_value = mock_bus_instance

        with MPU6500(mode='polling') as sensor:
            # 確認有開啟 I2C 並且執行了感測器喚醒與設定 (呼叫了三次 write_byte_data)
            assert mock_bus_instance.write_byte_data.call_count == 3
            assert sensor.bus is not None
        
        # 離開 with 區塊後，確保 I2C 資源有被乾淨釋放
        mock_bus_instance.close.assert_called_once()

    @patch('src.mpu6500.GPIO')
    @patch('src.mpu6500.SMBus')
    def test_context_manager_interrupt_mode(self, mock_smbus_class, mock_gpio_module):
        """
        測試 Interrupt 模式下的 GPIO 設定與清理
        """
        mock_bus_instance = MagicMock()
        mock_smbus_class.return_value = mock_bus_instance

        with MPU6500(mode='interrupt', int_pin=7):
            # 檢查是否有設定 GPIO
            mock_gpio_module.setmode.assert_called_once()
            mock_gpio_module.setup.assert_called_with(7, mock_gpio_module.IN)
            # 檢查是否有寫入 MPU 的中斷致能暫存器 (總寫入次數變 4 次)
            assert mock_bus_instance.write_byte_data.call_count == 4
            
        # 離開區塊後，確保 GPIO 資源有被清除
        mock_gpio_module.cleanup.assert_called_once_with(7)

    @patch('src.mpu6500.SMBus')
    def test_read_physical_data(self, mock_smbus_class):
        """
        測試讀取資料並轉換成正確的物理單位 (g 與 °/s)
        """
        mock_bus_instance = MagicMock()
        mock_smbus_class.return_value = mock_bus_instance
        
        # 模擬感測器回傳的 14 bytes 資料 (Raw Data)
        # 假設 Accel Z 讀到 16384 (應轉換為 1.0g)，Gyro X 讀到 1310 (應轉換為 10.0 °/s)
        # 16384 的 16 進位是 0x4000
        # 1310 的 16 進位是 0x051E
        mock_block_data = [
            0x00, 0x00, # Accel X = 0
            0x00, 0x00, # Accel Y = 0
            0x40, 0x00, # Accel Z = 16384 -> 1.0g
            0x00, 0x00, # Temp (略過不測)
            0x05, 0x1E, # Gyro X = 1310 -> 10.0 °/s
            0x00, 0x00, # Gyro Y = 0
            0x00, 0x00  # Gyro Z = 0
        ]
        mock_bus_instance.read_i2c_block_data.return_value = mock_block_data

        with MPU6500(mode='interrupt') as sensor:
            ax, ay, az, gx, gy, gz = sensor.read_physical_data()
            
            # 驗證數學轉換是否與我們預期一致
            assert ax == 0.0
            assert ay == 0.0
            assert az == 16384 / ACCEL_SCALE  # 應該要等於 1.0
            assert gx == 1310 / GYRO_SCALE    # 應該要等於 10.0
            assert gy == 0.0
            assert gz == 0.0