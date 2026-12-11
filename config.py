# -*- coding: utf-8 -*-
"""
TBH 挂机脚本 - 全局配置
所有可调参数集中在这里，改配置不需要动代码。
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
LOG_DIR = os.path.join(BASE_DIR, "logs")

# ---------- 截图模式 ----------
# "screen" = 全屏截图（推荐！Unity透明窗口用固定ROI不可靠，全屏匹配最稳）
# "window" = 只截游戏窗口矩形（需配合 GAME_ROI）
CAPTURE_MODE = "screen"

# ---------- 窗口查找 ----------
WINDOW_TITLE_KEYWORDS = [
    "tbh", "塔斯克巴", "taskbarhero", "task bar hero", "taskbar hero",
]
WINDOW_TITLE_EXACT = ""

# ---------- 游戏区域 ROI ----------
# 仅在 CAPTURE_MODE="window" 时生效。全屏模式忽略。
GAME_ROI = None
BRING_TO_FRONT_ON_CAPTURE = False

# ---------- 识别阈值 ----------
# 实测（2026-12-11）：宝箱置信度 0.90~0.94，物品图标 0.89~1.00，均远高于阈值
MATCH_THRESHOLD = 0.85          # 通用阈值，实测很准，无需大改
MATCH_THRESHOLD_SPECIAL = 0.88  # 特殊宝箱：已修正为单箱模板，分数0.93，可从严
MATCH_THRESHOLD_UI = 0.90       # 普通UI按钮：防止误匹配，从严
MATCH_THRESHOLD_SYNTH = 0.72    # 合成按钮有灰/亮两态外观差异大，阈值放低；可用性靠饱和度判断
MATCH_THRESHOLD_CUBE = 0.78     # 魔方图标(黄色立方体)在不同面板下实测约0.82，单独放低
MATCH_METHOD = "TM_CCOEFF_NORMED"
NMS_DISTANCE = 12

# ---------- 模板路径 ----------
TEMPLATES = {
    "chest_normal": "chests/chest_normal.png",
    "chest_special": "chests/chest_special.png",
    "ui_cube_tab": "ui/cube_tab.png",          # 魔方图标入口
    "ui_synth_button": "ui/synth_button.png",  # 合成按钮
    "ui_onekey": "ui/onekey.png",              # 一键填充按钮
    "item_white": "items/item_white.png",
    "item_green": "items/item_green.png",
    "item_blue": "items/item_blue.png",
}

# ---------- 行为参数 ----------
LOOP_INTERVAL = 0.4
CLICK_COOLDOWN = 0.25
ACTION_DELAY = 0.35
IDLE_ROUNDS_BEFORE_SLOW = 8
IDLE_LOOP_INTERVAL = 1.2
CHEST_CLICK_BUTTON = "left"

# ---------- 合成检查触发时机 ----------
# 用户实测：游戏不在主界面时按 Tab 唤不出功能面板，导致合成检查失败。
# 对策：优先在"开箱成功后"触发（此时确定在主界面且刚在游戏内点击过），定时检查作兜底。
SYNTH_AFTER_CHEST = True          # 开箱成功后触发一次合成检查（受下方冷却节流）
SYNTH_AFTER_CHEST_COOLDOWN = 12   # 开箱后触发的最小间隔（秒），避免频繁开面板打断开箱
SYNTH_CHECK_INTERVAL = 30         # 定时兜底间隔（秒）

# 唤菜单前归位：确保游戏是前台且处于主界面，避免 Tab 发给别的窗口 / 在非主界面按 Tab
PREPARE_MAIN_BEFORE_MENU = True   # 按 Tab 前：置前游戏窗口 + ESC 清掉残留弹窗
MAIN_RETURN_DELAY = 0.5           # 归位后等待（秒）
MAIN_SCREEN_CLICK_POINT = None    # 可选：归位时点击的游戏主界面安全点 (x, y) 屏幕坐标；None=不点击

SYNTH_QUALITIES = ["white", "green", "blue"]
SYNTH_COUNT_THRESHOLD = 9

# 合成按钮可用性判断：实测饱和度最能区分状态
#   灰色不可用：饱和度约 12，亮度约 64
#   蓝色高亮可用：饱和度约 156，亮度约 77
# 用饱和度阈值判定，比亮度区分度高得多。若误判可微调此值。
SYNTH_BUTTON_SATURATION_MIN = 80

# 打开魔方流程（用户实测确认）：
#   1. 按 Tab（或点菜单键）弹出功能面板
#   2. 面板里点黄色立方体魔方图标（ui_cube_tab）
#   3. 打开魔方合成界面
# 蓝水晶球是"关卡失败自动重试"开关，不是宝箱，不要点！
MENU_HOTKEY = "tab"           # 唤起功能面板的按键
OPEN_CUBE_METHOD = "icon"     # 通过点魔方图标打开（先按菜单键展开面板）
OPEN_CUBE_HOTKEY = "m"        # 备用：若游戏支持直接热键开魔方

# ---------- 日志 ----------
LOG_FILE = os.path.join(LOG_DIR, "tbh_bot.log")
LOG_MAX_LINES = 2000
GUI_MAX_LINES = 500
