import time
import datetime
import threading
from smbus2 import SMBus
import Jetson.GPIO as GPIO

# I2C 相關設定
I2C_BUS = 7          
MPU_ADDR = 0x68      

# MPU-6500 暫存器位址
PWR_MGMT_1 = 0x6B    
ACCEL_CONFIG = 0x1C  
GYRO_CONFIG = 0x1B   
INT_ENABLE = 0x38    
ACCEL_XOUT_H = 0x3B  
CONFIG = 0x1A        
SMPLRT_DIV = 0x19    
INT_PIN_CFG = 0x37   

CMD_WAKE_UP = 0x00      
CMD_INT_ENABLE = 0x01   
CFG_ACCEL_2G = 0x00     
CFG_GYRO_250 = 0x00     

ACCEL_SCALE = 16384.0   
GYRO_SCALE = 131.0      
MAX_RETRIES = 5
RETRY_DELAY = 0.01  

class MPU6500:
    """
    MPU-6500 驅動核心類別。
    以非阻塞背景事件 (add_event_detect) 處理硬體中斷，徹底解決 Errno 9 / Errno 16 衝突。
    """
    def __init__(self, mode='polling', int_pin=7):
        self.mode = mode
        self.int_pin = int_pin
        self.bus = None
        # 用於執行緒間同步的事件旗標
        self.data_ready_event = threading.Event()

    def __enter__(self):
        self.bus = SMBus(I2C_BUS)
        self._setup_sensor()

        if self.mode == 'interrupt':
            self._setup_interrupt()
            
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.bus:
            self.bus.close()
            
        if self.mode == 'interrupt':
            try:
                # 移除背景監聽事件後再清理腳位
                GPIO.remove_event_detect(self.int_pin)
                GPIO.cleanup(self.int_pin)
            except Exception:
                pass

    def _setup_sensor(self):
        self.bus.write_byte_data(MPU_ADDR, PWR_MGMT_1, CMD_WAKE_UP)
        time.sleep(0.1)  
        self.bus.write_byte_data(MPU_ADDR, CONFIG, 0x03)
        self.bus.write_byte_data(MPU_ADDR, SMPLRT_DIV, 19)
        self.bus.write_byte_data(MPU_ADDR, ACCEL_CONFIG, CFG_ACCEL_2G)
        self.bus.write_byte_data(MPU_ADDR, GYRO_CONFIG, CFG_GYRO_250)

    def _interrupt_callback(self, channel):
        """
        [背景執行緒] 當硬體 INT 腳位拉高時觸發，立起資料準備完畢的旗標。
        """
        self.data_ready_event.set()

    def _setup_interrupt(self):
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BOARD)
        
        try:
            GPIO.cleanup(self.int_pin)
        except Exception:
            pass
            
        GPIO.setup(self.int_pin, GPIO.IN)
        
        # 使用背景事件監聽取代阻塞等待
        GPIO.add_event_detect(self.int_pin, GPIO.RISING, callback=self._interrupt_callback)
        
        self.bus.write_byte_data(MPU_ADDR, INT_PIN_CFG, 0x10)
        self.bus.write_byte_data(MPU_ADDR, INT_ENABLE, CMD_INT_ENABLE)

    def _bytes_to_signed_int(self, high_byte, low_byte):
        value = (high_byte << 8) | low_byte
        return value - 65536 if value >= 32768 else value

    def _safe_i2c_read(self, register, length):
        for attempt in range(MAX_RETRIES):
            try:
                return self.bus.read_i2c_block_data(MPU_ADDR, register, length)
            except OSError as e:
                now = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
                if attempt < MAX_RETRIES - 1:
                    print(f"\r[{now}] [警告] I2C 重試中 ({attempt+1}/{MAX_RETRIES})...", end="")
                    time.sleep(RETRY_DELAY)
                else:
                    raise RuntimeError(f"硬體通訊中斷: {e}")

    def read_physical_data(self):
        if self.mode == 'interrupt':
            # 等待背景執行緒立起旗標 (最多等 1 秒避免程式卡死)
            self.data_ready_event.wait(timeout=1.0)
            self.data_ready_event.clear()
        else:
            time.sleep(0.05)

        block = self._safe_i2c_read(ACCEL_XOUT_H, 14)

        accel_x = self._bytes_to_signed_int(block[0], block[1]) / ACCEL_SCALE
        accel_y = self._bytes_to_signed_int(block[2], block[3]) / ACCEL_SCALE
        accel_z = self._bytes_to_signed_int(block[4], block[5]) / ACCEL_SCALE

        gyro_x = self._bytes_to_signed_int(block[8], block[9]) / GYRO_SCALE
        gyro_y = self._bytes_to_signed_int(block[10], block[11]) / GYRO_SCALE
        gyro_z = self._bytes_to_signed_int(block[12], block[13]) / GYRO_SCALE

        return (accel_x, accel_y, accel_z, gyro_x, gyro_y, gyro_z)


if __name__ == "__main__":
    import sys
    
    print("啟動 MPU-6500 感測器測試...")
    print("請按 Ctrl+C 結束測試。")
    print("-" * 50)
    
    # 使用 Polling 模式進行簡單測試
    try:
        with MPU6500(mode='interrupt') as sensor:
            while True:
                ax, ay, az, gx, gy, gz = sensor.read_physical_data()
                
                # \r 讓游標回到行首，end="" 避免換行，並補上空白清除舊字元
                sys.stdout.write(
                    f"\rAccel (g): X={ax:>5.2f} Y={ay:>5.2f} Z={az:>5.2f} | "
                    f"Gyro (°/s): X={gx:>7.2f} Y={gy:>7.2f} Z={gz:>7.2f}      "
                )
                sys.stdout.flush()
                
                #time.sleep(0.05)  # 10Hz 更新率，方便肉眼觀察
                
    except KeyboardInterrupt:
        print("\n\n測試結束，已安全釋放 I2C 資源。")
    except Exception as e:
        print(f"\n讀取發生錯誤: {e}")
