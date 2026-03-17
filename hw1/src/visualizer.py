"""
3D Mesh Visualizer Module
負責 3D 模型的渲染與視窗管理，以斜向俯視角 (Isometric view) 顯示一台立體飛機，
並在畫面上即時疊加顯示 Roll, Pitch, Yaw 角度。
"""
from typing import Tuple
import pygame
from pygame.locals import DOUBLEBUF, OPENGL, QUIT
from OpenGL.GL import (
    glBegin, glColor3f, glEnd, glVertex3f, glClear, glPushMatrix,
    glPopMatrix, glRotatef, glEnable, glClearColor,
    glWindowPos2d, glDrawPixels, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
    GL_TRIANGLES, GL_QUADS, GL_DEPTH_TEST, GL_RGBA, GL_UNSIGNED_BYTE
)
from OpenGL.GLU import gluPerspective, gluLookAt

from mpu6500 import MPU6500
from calibration import SensorCalibrator
from filter import ComplementaryFilter

WINDOW_WIDTH: int = 800
WINDOW_HEIGHT: int = 600
FPS_LIMIT: int = 30

COLOR_BG: Tuple[float, float, float, float] = (0.1, 0.1, 0.1, 1.0)
COLOR_TEXT: Tuple[int, int, int] = (255, 255, 255)
COLOR_TEXT_BG: Tuple[int, int, int] = (0, 0, 0)

FOV_Y: float = 45.0
Z_NEAR: float = 0.1
Z_FAR: float = 50.0


class AirplaneVisualizer:
    """
    飛機 3D 視覺化核心類別。
    負責 Pygame 視窗生命週期、OpenGL 渲染上下文、以及文字與 3D 網格的更新。
    """

    def __init__(self, width: int = WINDOW_WIDTH, height: int = WINDOW_HEIGHT) -> None:
        """
        初始化視覺化工具，設定視窗與 3D 環境。
        """
        try:
            pygame.init()
            pygame.font.init()

            self.display_size = (width, height)
            pygame.display.set_mode(self.display_size, DOUBLEBUF | OPENGL)
            pygame.display.set_caption("IMU 3D Visualizer - Isometric View")

            self.font = pygame.font.SysFont('arial', 24)
            self.clock = pygame.time.Clock()

            self._setup_opengl()
        except Exception as e:
            raise RuntimeError(f"初始化視覺化視窗失敗: {e}")

    def _setup_opengl(self) -> None:
        """
        設定 OpenGL 投影矩陣、深度測試與斜向俯視攝影機視角。
        """
        glEnable(GL_DEPTH_TEST)
        glClearColor(*COLOR_BG)

        aspect_ratio = self.display_size[0] / self.display_size[1]
        gluPerspective(FOV_Y, aspect_ratio, Z_NEAR, Z_FAR)

        gluLookAt(
            0.0, 15.0, 0.0,
            0.0, 0.0, 0.0,
            0.0, 0.0, 1.0
        )

    def _draw_airplane_mesh(self) -> None:
        """
        繪製立體戰鬥機 3D 網格。
        包含機身(QUADS)、機鼻(TRIANGLES)、主翼(QUADS)與垂直尾翼(TRIANGLES)。
        """
        glBegin(GL_QUADS)
        glColor3f(0.6, 0.6, 0.6)
        glVertex3f(-0.5, 0.5, 2.0)
        glVertex3f(0.5, 0.5, 2.0)
        glVertex3f(0.5, 0.5, -3.0)
        glVertex3f(-0.5, 0.5, -3.0)

        glColor3f(0.4, 0.4, 0.4)
        glVertex3f(-0.5, -0.5, 2.0)
        glVertex3f(0.5, -0.5, 2.0)
        glVertex3f(0.5, -0.5, -3.0)
        glVertex3f(-0.5, -0.5, -3.0)
        glVertex3f(-0.5, 0.5, 2.0)
        glVertex3f(-0.5, -0.5, 2.0)
        glVertex3f(-0.5, -0.5, -3.0)
        glVertex3f(-0.5, 0.5, -3.0)
        glVertex3f(0.5, 0.5, 2.0)
        glVertex3f(0.5, -0.5, 2.0)
        glVertex3f(0.5, -0.5, -3.0)
        glVertex3f(0.5, 0.5, -3.0)
        glEnd()

        glBegin(GL_TRIANGLES)
        glColor3f(0.3, 0.7, 0.9)
        glVertex3f(0.0, 0.0, 4.0)
        glVertex3f(-0.5, 0.5, 2.0)
        glVertex3f(0.5, 0.5, 2.0)

        glVertex3f(0.0, 0.0, 4.0)
        glVertex3f(-0.5, -0.5, 2.0)
        glVertex3f(0.5, -0.5, 2.0)

        glVertex3f(0.0, 0.0, 4.0)
        glVertex3f(-0.5, 0.5, 2.0)
        glVertex3f(-0.5, -0.5, 2.0)

        glVertex3f(0.0, 0.0, 4.0)
        glVertex3f(0.5, 0.5, 2.0)
        glVertex3f(0.5, -0.5, 2.0)
        glEnd()

        glBegin(GL_QUADS)
        glColor3f(0.1, 0.4, 0.8)
        glVertex3f(-4.0, 0.0, -1.0)
        glVertex3f(4.0, 0.0, -1.0)
        glVertex3f(4.0, 0.0, 1.0)
        glVertex3f(-4.0, 0.0, 1.0)

        glColor3f(0.2, 0.8, 0.2)
        glVertex3f(-2.0, 0.2, -3.0)
        glVertex3f(2.0, 0.2, -3.0)
        glVertex3f(2.0, 0.2, -2.0)
        glVertex3f(-2.0, 0.2, -2.0)
        glEnd()

        glBegin(GL_TRIANGLES)
        glColor3f(0.9, 0.2, 0.2)
        glVertex3f(0.0, 0.5, -2.0)
        glVertex3f(0.0, 2.5, -3.0)
        glVertex3f(0.0, 0.5, -3.0)
        glEnd()

    def _render_text_overlay(self, roll: float, pitch: float, yaw: float, audio_msg: str) -> None:
        """
        將姿態角度轉換為文字並繪製在視窗左下角。
        """
        text_str = f"R: {roll:>5.1f}  P: {pitch:>5.1f}  Y: {yaw:>5.1f}  |  Audio: [{audio_msg}]"
        text_surface = self.font.render(text_str, True, COLOR_TEXT, COLOR_TEXT_BG)
        text_data = pygame.image.tostring(text_surface, "RGBA", True)
        width, height = text_surface.get_size()

        padding_x = 15
        padding_y = self.display_size[1] - height - 15

        glWindowPos2d(padding_x, padding_y)
        glDrawPixels(width, height, GL_RGBA, GL_UNSIGNED_BYTE, text_data)

    def update(self, roll: float, pitch: float, yaw: float, audio_msg: str = "") -> str:
        """
        接收最新的角度資訊與語音訊息，執行旋轉矩陣並重新渲染畫面。
        """
        action = "CONTINUE"
        for event in pygame.event.get():
            if event.type == QUIT:
                return "QUIT"
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_m or event.key == pygame.K_LSHIFT:
                    # [除錯用] 強制攔截鍵盤訊號
                    print("\n\n🔔 [DEBUG] 成功攔截到鍵盤訊號！準備切換模式...\n")
                    action = "TOGGLE_MODE"

        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glPushMatrix()

        glRotatef(yaw, 0.0, 1.0, 0.0)
        glRotatef(pitch, 1.0, 0.0, 0.0)
        glRotatef(roll, 0.0, 0.0, 1.0)

        self._draw_airplane_mesh()
        glPopMatrix()

        self._render_text_overlay(roll, pitch, yaw, audio_msg)

        pygame.display.flip()

        return action

    def close(self) -> None:
        """
        安全關閉 Pygame 與 OpenGL 資源。
        """
        pygame.quit()


def run_integration_test() -> None:
    """
    整合測試函式：串接感測器、校正模組、濾波器與視覺化介面。
    包裝在 try...except 中以確保硬體資源在報錯時能安全釋放。
    """
    visualizer = None
    try:
        visualizer = AirplaneVisualizer()
        comp_filter = ComplementaryFilter(alpha=0.98)

        print("啟動 3D 視覺化模組 (Isometric View)...")

        with MPU6500(mode='polling') as sensor:
            calibrator = SensorCalibrator(sensor)

            if not calibrator.load_calibration():
                calibrator.run_calibration()

            print("\n開始即時渲染！請轉動感測器。")

            running = True
            while running:
                raw_data = sensor.read_physical_data()
                corrected_data = calibrator.apply_bias(raw_data)
                roll, pitch, yaw = comp_filter.update(corrected_data)

                # 呼叫視覺化更新，若視窗被關閉則跳出迴圈
                result = visualizer.update(roll, pitch, yaw, "Test Mode")
                if result == "QUIT":
                    running = False

    except Exception as e:
        print(f"\n[系統例外] 程式執行發生錯誤: {e}")
    finally:
        if visualizer:
            visualizer.close()
        print("\n視覺化結束，已安全關閉所有資源。")


if __name__ == "__main__":
    run_integration_test()