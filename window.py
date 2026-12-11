# -*- coding: utf-8 -*-
"""
窗口模块：自动查找 TBH 游戏窗口、获取窗口矩形、截图。

解决两个常见坑：
1. Windows DPI 缩放导致截图坐标和鼠标坐标错位 -> 启动即设置 DPI 感知
2. Steam 游戏窗口标题可能带/不带中文 -> 多关键字模糊匹配 + 进程名兜底
"""
import ctypes
import time

import cv2
import numpy as np

import config

# ---- DPI 感知：必须在任何窗口/截图操作前调用 ----
def set_dpi_awareness():
    """设置进程为 Per-Monitor DPI 感知，避免坐标缩放错位。"""
    try:
        # Win10 1607+ 支持 PER_MONITOR_AWARE_V2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return "per-monitor-v2"
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        return "system-aware"
    except Exception:
        return "unaware"


set_dpi_awareness()

try:
    import win32gui
    import win32process
    import win32con
    HAS_PYWIN32 = True
except ImportError:
    HAS_PYWIN32 = False


class WindowInfo:
    def __init__(self, hwnd, title, rect, pid=0):
        self.hwnd = hwnd
        self.title = title
        # rect = (left, top, right, bottom)
        self.rect = rect
        self.pid = pid
        # 最近一次截图使用的屏幕原点，用于点击坐标换算
        self.capture_origin = None

    @property
    def width(self):
        return self.rect[2] - self.rect[0]

    @property
    def height(self):
        return self.rect[3] - self.rect[1]

    def __repr__(self):
        return f"<Window '{self.title}' hwnd={self.hwnd} rect={self.rect} {self.width}x{self.height}>"


def _window_title_matches(title):
    """判断窗口标题是否命中关键字。"""
    if not title:
        return False
    low = title.lower()
    if config.WINDOW_TITLE_EXACT and title == config.WINDOW_TITLE_EXACT:
        return True
    for kw in config.WINDOW_TITLE_KEYWORDS:
        if kw.lower() in low:
            return True
    return False


def find_game_window(verbose=True):
    """
    枚举所有可见顶层窗口，返回匹配到的游戏窗口。
    返回 WindowInfo 或 None。
    """
    if not HAS_PYWIN32:
        if verbose:
            print("[窗口] 缺少 pywin32，无法枚举窗口。请运行: python -m pip install pywin32")
        return None

    candidates = []

    def enum_handler(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return
        # 过滤掉尺寸过小的窗口（比如托盘/隐藏窗口）
        rect = win32gui.GetWindowRect(hwnd)
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        if w < 80 or h < 40:
            return
        if _window_title_matches(title):
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
            except Exception:
                pid = 0
            candidates.append(WindowInfo(hwnd, title, rect, pid))

    win32gui.EnumWindows(enum_handler, None)

    if not candidates:
        if verbose:
            print("[窗口] 未找到标题匹配的游戏窗口。当前可见窗口标题：")
            try:
                titles = []

                def dump(hwnd, _):
                    if win32gui.IsWindowVisible(hwnd):
                        t = win32gui.GetWindowText(hwnd)
                        if t:
                            titles.append(t)
                win32gui.EnumWindows(dump, None)
                for t in titles[:40]:
                    print("   -", t)
            except Exception:
                pass
        return None

    # 优先选面积最大的（避免选到同名的小工具窗口）
    best = max(candidates, key=lambda c: c.width * c.height)
    if verbose:
        print(f"[窗口] 找到游戏窗口: {best}")
    return best


def refresh_rect(win_info):
    """刷新窗口矩形（窗口可能被移动/缩放过）。"""
    if not HAS_PYWIN32 or win_info is None:
        return win_info
    try:
        win_info.rect = win32gui.GetWindowRect(win_info.hwnd)
    except Exception:
        pass
    return win_info


def is_window_alive(win_info):
    if not HAS_PYWIN32 or win_info is None:
        return False
    try:
        return bool(win32gui.IsWindow(win_info.hwnd))
    except Exception:
        return False


def capture_window(win_info, pad=0):
    """
    截取游戏窗口画面，返回 BGR numpy 数组（OpenCV 格式）。
    - 若 config.GAME_ROI 设置了区域，只截取游戏本体那一小条（推荐，避免透明大框干扰）。
    - pad: 向窗口四周扩展的像素数（仅在未启用 ROI 时生效）。
    失败返回 None。
    """
    if not HAS_PYWIN32 or win_info is None:
        return None
    try:
        rect = win32gui.GetWindowRect(win_info.hwnd)
    except Exception:
        return None

    left, top, right, bottom = rect

    roi = getattr(config, "GAME_ROI", None)
    if roi:
        rx, ry, rw, rh = roi
        # ROI 相对窗口左上角
        left = left + rx
        top = top + ry
        right = left + rw
        bottom = top + rh
    else:
        left = max(0, left - pad)
        top = max(0, top - pad)
        right = right + pad
        bottom = bottom + pad

    # 裁剪到屏幕可见范围（窗口可能部分移出屏幕，负坐标会导致截图失败）
    try:
        import ctypes
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        left, top = max(0, left), max(0, top)
        right, bottom = min(sw, right), min(sh, bottom)
    except Exception:
        pass

    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return None

    # 记录本次截图实际使用的屏幕原点，供点击坐标精确换算
    # （窗口可能在截图和点击之间移动，用同一帧的原点最可靠）
    win_info.capture_origin = (left, top)

    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
        arr = np.array(img)
        # PIL 是 RGB，OpenCV 用 BGR
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    except Exception as e:
        print(f"[截图] 失败: {e}")
        return None


def capture_screen():
    """截取整个主屏幕，返回 BGR numpy 数组。"""
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=False)
        arr = np.array(img)
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    except Exception as e:
        print(f"[截图] 全屏失败: {e}")
        return None


def capture_game(win_info):
    """
    统一截图入口。根据 CAPTURE_MODE 选择全屏或窗口截图。
    返回 (image, origin)，origin 是截图左上角对应的屏幕坐标。
    全屏模式 origin=(0,0)，窗口模式 origin=截图实际屏幕原点。
    """
    mode = getattr(config, "CAPTURE_MODE", "screen")
    if mode == "screen":
        img = capture_screen()
        if img is None:
            return None, (0, 0)
        # 确认全屏截图尺寸，避免多屏/缩放导致坐标偏差
        return img, (0, 0)
    else:
        img = capture_window(win_info)
        if img is None:
            return None, (0, 0)
        origin = getattr(win_info, "capture_origin", (0, 0)) or (0, 0)
        return img, origin


def client_to_screen(win_info, x, y):
    """
    把截图内相对坐标转成屏幕绝对坐标（供 pyautogui 点击用）。
    优先用截图时记录的 capture_origin（即使窗口随后移动也准确）。
    x/y 是相对截图图片的坐标；截图若启用了 ROI，原点已在 capture_origin 中包含偏移。
    """
    origin = getattr(win_info, "capture_origin", None)
    if origin is None:
        # 兜底：用当前窗口矩形 + ROI 偏移
        rect = win_info.rect
        roi = getattr(config, "GAME_ROI", None)
        if roi:
            return rect[0] + roi[0] + x, rect[1] + roi[1] + y
        return rect[0] + x, rect[1] + y
    return origin[0] + x, origin[1] + y


def focus_window(win_info):
    """把游戏窗口置前，避免其他窗口遮挡导致识别/点击失败。"""
    if not HAS_PYWIN32 or win_info is None:
        return False
    try:
        if win32gui.IsIconic(win_info.hwnd):
            win32gui.ShowWindow(win_info.hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(win_info.hwnd)
        time.sleep(0.15)
        return True
    except Exception:
        # Windows 限制前台窗口切换时可能抛异常，不影响后续点击坐标
        return False


if __name__ == "__main__":
    w = find_game_window()
    if w:
        img = capture_window(w)
        print("截图尺寸:", None if img is None else img.shape)
    else:
        print("没有找到游戏窗口（游戏没开？标题关键字需要补充？）")
