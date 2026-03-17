"""
MPU-6500 雙模式壓力測試腳本 (modetest.py)
目的：測試 polling 與 interrupt 模式在無軟體容錯保護下，各自的硬體存活時間。
"""
import time
import traceback
from mpu6500 import MPU6500

def stress_test_mode(mode_name):
    print(f"\n[{mode_name.upper()} 模式] 壓力測試開始...")
    start_time = time.time()
    error_log = "無錯誤，完美運行"
    read_count = 0
    
    try:
        # 使用未修改容錯機制的 MPU6500
        with MPU6500(mode=mode_name) as sensor:
            while True:
                sensor.read_physical_data()
                read_count += 1
                
                # Polling 模式加上合理的等待時間 (20Hz)
                if mode_name == 'polling':
                    time.sleep(0.05)
                    
                # 每讀取 1000 次印出一個點，讓你知道程式還沒當機
                if read_count % 1000 == 0:
                    print(".", end="", flush=True)
                    
    except KeyboardInterrupt:
        error_log = "使用者手動中斷 (Ctrl+C)"
    except Exception:
        # 攔截崩潰瞬間的錯誤日誌
        error_log = traceback.format_exc()
        
    total_time = time.time() - start_time
    print(f"\n[{mode_name.upper()} 模式] 崩潰！測試結束。")
    return total_time, read_count, error_log


if __name__ == "__main__":
    print("=== MPU-6500 雙模式生存測試 ===")
    print("警告：此測試將跑到硬體 Errno 121 報錯為止，請耐心等待。")
    print("若想提早結束，請按 Ctrl+C。")
    
    # 1. 測試 Polling 模式
    poll_time, poll_count, poll_log = stress_test_mode('polling')
    
    # 休息 3 秒，讓 I2C 匯流排與感測器內部暫存器狀態冷卻/重置
    print("\n系統冷卻 3 秒後，準備開始 Interrupt 模式測試...")
    time.sleep(3)
    
    # 2. 測試 Interrupt 模式
    int_time, int_count, int_log = stress_test_mode('interrupt')
    
    # 3. 彙整報告
    report = f"""
=========================================
[測試報告] MPU-6500 雙模式生存時間比較
=========================================
【Polling 模式】
存活時間: {poll_time:.2f} 秒 (約 {poll_time/60:.2f} 分鐘)
成功讀取: {poll_count} 次
Bug Log:
{poll_log}
-----------------------------------------
【Interrupt 模式】
存活時間: {int_time:.2f} 秒 (約 {int_time/60:.2f} 分鐘)
成功讀取: {int_count} 次
Bug Log:
{int_log}
=========================================
    """
    
    # 印出報告
    print(report)
    
    # 寫入檔案保存
    with open("bug_log.txt", "w", encoding="utf-8") as f:
        f.write(report)
    print("詳細報告已成功儲存至當前目錄的 bug_log.txt")
