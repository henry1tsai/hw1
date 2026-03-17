"""
Audio Announcer Module (audio.py)
負責非阻塞 (Non-blocking) 的語音廣播。
精準判定：靜止、震動、傾斜 (Roll left/right, Pitch up/down, Yawing) 以及回到平放狀態。
"""
import os
import time
import queue
import threading
import math
from typing import Optional

COOLDOWN_TIME = 1.5      # 語音冷卻時間 (秒)
SHAKE_THRESHOLD = 1.5    # 綜合加速度大於 1.5g 視為搖晃 (Shake)
LEVEL_THRESHOLD = 5.0    # 角度大於 5 度才視為有動作 (放寬閾值，避免雜訊干擾)

class AudioAnnouncer:
    def __init__(self, cooldown: float = COOLDOWN_TIME) -> None:
        self.message_queue: queue.Queue = queue.Queue()
        self.running: bool = False
        self.audio_thread: Optional[threading.Thread] = None
        self.cooldown: float = cooldown
        self.last_announce_time: float = 0.0
        
        # 狀態機追蹤變數
        self.is_level: bool = True               # 追蹤是否在水平面上
        self.current_state: str = "System Ready" # 追蹤當前的物理狀態
        self.latest_message: str = "System Ready" 

    def start(self) -> None:
        """啟動背景語音執行緒，確保絕對不阻塞 3D 渲染"""
        self.running = True
        self.audio_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.audio_thread.start()

    def stop(self) -> None:
        """安全關閉語音執行緒"""
        self.running = False
        if self.audio_thread:
            self.audio_thread.join(timeout=1.0)

    def _queue_announcement(self, message: str) -> None:
        """將欲播報的文字放入佇列，並更新畫面顯示"""
        self.latest_message = message
        self.current_state = message
        self.last_announce_time = time.time()
        self.message_queue.put(message)

    def _worker_loop(self) -> None:
        """背景執行緒：專門負責呼叫作業系統的 TTS 引擎發聲"""
        while self.running:
            try:
                msg = self.message_queue.get(timeout=0.1)
                # 呼叫 Linux 內建的 espeak 發音。若沒接喇叭，不影響程式運行
                os.system(f"espeak '{msg}' > /dev/null 2>&1")
            except queue.Empty:
                continue

    def process_sensor_state(self, roll: float, pitch: float, ax: float, ay: float, az: float, motion_state: str) -> None:
        """
        分析感測器數據，決定是否觸發語音。
        使用專業航空術語：Roll left/right, Pitch up/down
        """
        now = time.time()
        
        # ====================================================
        # 1. 最高優先級：偵測劇烈搖晃 (Shake)
        # ====================================================
        accel_magnitude = math.sqrt(ax**2 + ay**2 + az**2)
        if accel_magnitude > SHAKE_THRESHOLD:
            # 如果正在搖晃，不受嚴格 Cooldown 限制，但還是稍微節流避免破音
            if now - self.last_announce_time >= 1.0 or self.current_state != "Shaking detected":
                self._queue_announcement("Shaking detected")
                self.is_level = False
            return

        # ====================================================
        # 2. 判斷是否處於「物理水平」 (Return to flat)
        # ====================================================
        is_currently_level = abs(roll) < LEVEL_THRESHOLD and abs(pitch) < LEVEL_THRESHOLD

        if is_currently_level and not self.is_level:
            # 只有從「非水平」回到「水平」的瞬間，才觸發這句話！
            self._queue_announcement("Returning to level")
            self.is_level = True
            return
        elif not is_currently_level and self.is_level:
            self.is_level = False

        # 以下狀態受 Cooldown 冷卻時間限制，避免語音重疊或瘋狂洗版
        if now - self.last_announce_time < self.cooldown:
            return

        # ====================================================
        # 3. 判斷靜止狀態 (Stationary)
        # ====================================================
        if motion_state == "Stationary":
            if self.current_state != "Stationary":
                self._queue_announcement("Stationary")
            return

        # ====================================================
        # 4. 判斷傾斜與旋轉 (專業術語：Roll / Pitch / Yaw)
        # ====================================================
        msg = ""
        if motion_state == "Roll":
            # 👉 [微調提示] 如果你發現往右翻，卻說 Roll left，只要把這行的 right 和 left 互換即可！
            msg = "Roll right" if roll > LEVEL_THRESHOLD else "Roll left"
        elif motion_state == "Pitch":
            # 👉 [微調提示] 如果你發現機頭往上，卻說 Pitch down，只要把這行的 down 和 up 互換即可！
            msg = "Pitch down" if pitch > LEVEL_THRESHOLD else "Pitch up"
        elif motion_state == "Yaw":
            msg = "Yawing"
        
        # 如果偵測到動作改變，或者同一個動作持續了很久(想再次提醒)，就發聲
        if msg and msg != self.current_state:
            self._queue_announcement(msg)