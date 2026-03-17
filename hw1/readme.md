# Edge AI Sensor System: IMU 3D Visualizer + USB Audio

## 專案概述 (Project Overview)

本專案為一個完整的邊緣 AI 感測器系統，運行於 Jetson Orin Nano Super 開發板。系統能即時透過 I2C 讀取 MPU-6500 六軸感測器 (加速度計與陀螺儀) 的數據，經過靜態校正與互補濾波器 (Complementary Filter) 處理後，計算出穩定的姿態角度 (Roll, Pitch, Yaw)。最終，系統不僅會在畫面上以「上帝視角」即時渲染一台隨感測器同步轉動的 3D 飛機模型，同時也會在背景執行緒監控姿態，透過終端機輸出對應的狀態文字 (模擬 USB 語音播報)，達成非同步的即時互動回饋。

---

## 系統架構 (System Architecture)

本系統採用嚴格的物件導向 (OOP) 設計，每個檔案包含單一主要類別，並確保關注點分離。資料流向如下：
```text
[ Hardware ]      [ Data Processing ]             [ Output / UI ]
 MPU-6500   --->  SensorCalibrator   ---> ComplementaryFilter ---> AirplaneVisualizer (3D Mesh)
 (I2C/INT)        (Bias correction)       (Roll, Pitch, Yaw)   |
                                                               +-> AudioAnnouncer (Background Thread)
```

---

## 核心模組說明 (Component Descriptions)

| 模組 | 類別 | 說明 |
|------|------|------|
| `mpu6500.py` | `MPU6500 Driver` | 負責底層硬體通訊。實作 `MPU6500` 類別，支援 Polling 與 Interrupt 雙模式。內建暫存器設定 (降速至 50Hz、開啟低通濾波) 與 I2C 通訊的 5 次容錯重試機制。 |
| `calibration.py` | `Calibration Module` | 實作 `SensorCalibrator` 類別。負責在靜止狀態下收集 200 筆樣本計算零偏誤差 (Bias)，具備晃動重試機制，並將結果儲存/讀取至 `calibration.yaml`。 |
| `filter.py` | `Complementary Filter` | 實作 `ComplementaryFilter` 類別。融合加速度計與陀螺儀數據，預設以 `alpha=0.98` 進行濾波，輸出平滑的 Roll, Pitch, Yaw 角度。 |
| `visualizer.py` | `3D Mesh Visualizer` | 實作 `AirplaneVisualizer` 類別。使用 Pygame 與 PyOpenGL 建立上帝俯視角 (Top-down view) 的 3D 飛機模型，處理座標軸映射，並即時疊加文字角度資訊。 |
| `audio.py` | `USB Audio Feedback (Mocked)` | 實作 `AudioAnnouncer` 類別。使用 Producer-Consumer 模式 (Queue + Thread)，在背景監控傾斜 (>20°) 與搖晃 (>2.0g) 事件並輸出文字，避免阻塞 3D 渲染主執行緒。 |
| `main.py` | `Main Application` | 實作 `EdgeAISensorSystem` 類別。系統總指揮塔，負責初始化所有模組，引導使用者完成 7 步驟測量，並將歷程持續記錄至 CSV 檔案中。 |

---

## 開發環境與依賴套件 (Dependencies)

本專案使用 `pdm` 進行套件管理。

- **Python**: 3.10.* (Ubuntu OS)
- **smbus2**: 用於 Jetson 與 MPU-6500 之間的 I2C 通訊
- **Jetson.GPIO**: 用於監聽 MPU-6500 發出的硬體中斷 (Interrupt) 邊緣訊號
- **PyOpenGL & pygame**: 提供硬體加速的 3D 渲染視窗與模型繪製
- **pyyaml**: 用於儲存與讀取感測器的校正參數設定檔

---

## 安裝與執行方式 (How to Set Up & Run)

### 1. 硬體接線 (Interrupt 模式)
```
VCC -> 3.3V (Pin 1)  |  GND -> GND (Pin 6)
SCL -> I2C SCL (Pin 5)  |  SDA -> I2C SDA (Pin 3)
INT -> GPIO (Pin 7)  (必須加上 10 kΩ 上拉電阻連接至 3.3V)
```

### 2. 環境安裝
```bash
git clone <your_repo_link>
cd hw1
pdm install
```

### 3. 執行指令

執行主程式 (包含校正、7 步驟測量、3D 渲染與資料寫入)。注意：因需監聽硬體中斷腳位，必須以 `sudo` 權限執行。
```bash
sudo /home/jetson/hw1/.venv/bin/python src/main.py
```

---

## Interrupt vs Polling 模式比較 (Mode Comparison)

我們針對兩種模式進行了無容錯保護的極限壓力測試 (Stress Test)，直到發生 `Errno 121 Remote I/O error` 為止，結果如下：

| 模式 | 存活時間 | 成功讀取次數 | 平均頻率 |
|------|----------|--------------|----------|
| Polling 模式 (`time.sleep(0.05)`) | 25.78 分鐘 | 30,239 次 | 19.5 Hz |
| Interrupt 模式 (感測器設為 50Hz) | 26.19 分鐘 | 78,023 次 | 49.6 Hz |

### 分析與結論

- **Sample Timing (取樣一致性)**: Interrupt 模式由硬體時脈精準控制 (50Hz)，取樣時間點極度一致；Polling 模式受限於作業系統的進程排程，時間間隔會有微小浮動。
- **CPU Usage (運算資源)**: Interrupt 模式採用阻塞等待 (`wait_for_edge`)，在感測器未準備好時 CPU 可完全休眠，大幅節省效能；Polling 模式需不斷輪詢，即使加上 `sleep` 仍會佔用較多 CPU 資源。
- **When to choose (實務應用)**: 在注重即時反應與省電的邊緣運算設備 (如無人機、穿戴裝置)，Interrupt 是唯一選擇。Polling 僅適合沒有多餘 GPIO 腳位或對時序要求極低的簡單專案。

---

## 開發挑戰與問題排除 (Development Challenges & Troubleshooting)

在系統開發過程中，我們解決了幾個重大的軟硬整合問題：

### 中斷風暴與 I2C 崩潰 (Errno 121)

- **問題**: 初始切換至 Interrupt 模式時，程式瞬間崩潰並拋出 `Remote I/O Error`。
- **原因**: MPU-6500 預設內部取樣率極高，且未設定自動清除中斷標記，導致 Jetson 被每秒數千次的中斷訊號癱瘓。加上測試初期麵包板左右兩側電源軌未導通，導致 10k 上拉電阻懸空 (Floating)，引入大量雜訊。
- **解法**: 修正麵包板跳線。在程式中寫入 `0x1A` 啟用低通濾波，寫入 `0x19` 降速至 50Hz，並設定 `0x37` 讓讀取資料時自動清除中斷狀態。

### 偶發性硬體斷線

- **問題**: 即使設定正確，系統在運行約 25 分鐘後仍會偶發性拋出 `Errno 121`。
- **原因**: 麵包板與杜邦線容易產生天線效應 (EMI)，微小的環境雜訊干擾了 I2C 的 ACK 訊號。
- **解法**: 在 `mpu6500.py` 中實作了 `_safe_i2c_read`，加入 5 次容錯重試機制 (Retry Mechanism)，大幅提升系統強韌度。

---

## 已知限制 (Known Limitations)

- **Yaw Drift (偏航角漂移)**: 由於 MPU-6500 為 6 軸感測器，缺乏磁力計 (Magnetometer) 作為絕對的 Z 軸參考點。因此 Yaw 的計算純靠陀螺儀積分，在長時間運行下產生逐漸偏移的現象是符合物理預期的。
- **USB 語音模組模擬**: 考量目前缺乏實體 USB 揚聲器，本專案先以 Producer-Consumer 背景執行緒將語音事件輸出至終端機，為未來整合 `edge-tts` 預留了完美的擴充空間。

---

## 團隊成員 (Team Members)

- 蔡昇翰（611406004）
- 林彥廷（611406011）