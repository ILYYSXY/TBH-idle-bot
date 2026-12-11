# -*- coding: utf-8 -*-
"""
挂机主逻辑：状态机 + 模拟点击。

游戏结构（根据实测截图）：
  - 平时：底部战斗条挂机，宝箱出现在战斗条里 -> 点击开启
  - 合成：定时打开魔方面板 -> 检测同色物品是否够9个 -> 一键合成 -> 关闭面板回到战斗条

坐标方案：全屏截图，识别坐标即屏幕坐标（Unity窗口是透明大框，不用窗口矩形）。

设计原则：
  - 所有动作都可被 stop_event 中断
  - 点击有冷却，防止误触
  - 任何一步失败都不崩溃，记日志后继续下一轮
"""
import os
import threading
import time

import pyautogui

import config
import vision
import window
from bot_logger import log

pyautogui.FAILSAFE = True          # 鼠标甩到左上角可紧急停止
pyautogui.PAUSE = 0.05


class BotState:
    IDLE = "待机"
    SCANNING = "扫描宝箱"
    OPENING_CHEST = "开箱"
    CHECKING_SYNTH = "检查合成"
    SYNTHESIZING = "魔方合成"
    STOPPED = "已停止"
    ERROR = "异常"


class TBHBot:
    def __init__(self, gui=None):
        self.gui = gui
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.thread = None
        self.win = None
        self.store = vision.TemplateStore()
        self.state = BotState.IDLE
        self.stats = {
            "chest_normal": 0,
            "chest_special": 0,
            "synth": 0,
            "errors": 0,
            "start_time": None,
        }
        self._last_click = 0
        self._idle_rounds = 0
        self._last_synth_check = 0
        self._screenshot_origin = (0, 0)   # 最近一帧截图的屏幕原点
        self.debug_dir = os.path.join(config.BASE_DIR, "debug_frames")

    # ---------- 对外控制 ----------
    def start(self):
        if self.thread and self.thread.is_alive():
            log.warn("脚本已在运行")
            return
        self.stop_event.clear()
        self.pause_event.clear()
        self._last_synth_check = 0
        self.thread = threading.Thread(target=self._run, daemon=True, name="TBH-Bot")
        self.thread.start()
        log.success("脚本已启动")

    def stop(self):
        self.stop_event.set()
        self.state = BotState.STOPPED
        log.info("收到停止指令，将在当前步骤后退出")

    def pause(self):
        if self.pause_event.is_set():
            self.pause_event.clear()
            log.info("已继续")
        else:
            self.pause_event.set()
            log.info("已暂停")

    def is_running(self):
        return bool(self.thread and self.thread.is_alive())

    def set_state(self, s):
        self.state = s
        if self.gui:
            try:
                self.gui.on_state(s)
            except Exception:
                pass

    def _wait_or_stop(self, seconds):
        self.stop_event.wait(seconds)
        return self.stop_event.is_set()

    def _check_pause(self):
        while self.pause_event.is_set() and not self.stop_event.is_set():
            time.sleep(0.2)

    # ---------- 截图 / 点击 ----------
    def _capture(self):
        """统一截图，记录原点。返回 BGR 图或 None。"""
        img, origin = window.capture_game(self.win)
        self._screenshot_origin = origin
        return img

    def _click(self, x, y, button="left"):
        """带冷却的屏幕绝对坐标点击。"""
        now = time.time()
        elapsed = now - self._last_click
        if elapsed < config.CLICK_COOLDOWN:
            time.sleep(config.CLICK_COOLDOWN - elapsed)
        try:
            if button == "right":
                pyautogui.click(x, y, button="right")
            else:
                pyautogui.click(x, y)
            self._last_click = time.time()
            return True
        except Exception as e:
            log.error(f"点击失败 ({x},{y}): {e}")
            self.stats["errors"] += 1
            return False

    def _click_match(self, m, button="left"):
        """点击一个识别结果（截图坐标 -> 屏幕坐标）。"""
        # 全屏模式下 origin=(0,0)，坐标即屏幕坐标；窗口模式加偏移
        sx = self._screenshot_origin[0] + m.center[0]
        sy = self._screenshot_origin[1] + m.center[1]
        ok = self._click(sx, sy, button)
        if ok:
            log.info(f"点击 {m.template_name} 于屏幕({sx},{sy}) 置信度{m.score:.2f}")
        time.sleep(config.ACTION_DELAY)
        return ok

    def _save_debug(self, screen, tag):
        if screen is None:
            return
        os.makedirs(self.debug_dir, exist_ok=True)
        path = os.path.join(self.debug_dir, f"{tag}_{int(time.time())}.png")
        try:
            from PIL import Image
            import cv2
            Image.fromarray(cv2.cvtColor(screen, cv2.COLOR_BGR2RGB)).save(path)
            log.debug(f"调试截图: {path}")
        except Exception:
            pass

    # ---------- 主循环 ----------
    def _run(self):
        log.info("=" * 50)
        self.stats["start_time"] = time.time()
        self.store.load_all()
        self._report_templates()

        self.win = window.find_game_window()
        if self.win is None:
            log.error("找不到游戏窗口！请确认游戏已启动、标题含 TBH/塔斯克巴/TaskBarHero")
            self.stats["errors"] += 1
            return
        log.success(f"已锁定窗口: {self.win.title}  (截图模式: {config.CAPTURE_MODE})")

        while not self.stop_event.is_set():
            self._check_pause()
            if self.stop_event.is_set():
                break

            if not window.is_window_alive(self.win):
                log.warn("游戏窗口消失，尝试重新查找...")
                self.win = window.find_game_window()
                if self.win is None:
                    if self._wait_or_stop(2):
                        break
                    continue
                log.success(f"重新锁定窗口: {self.win.title}")

            try:
                self._one_cycle()
            except Exception as e:
                log.error(f"主循环异常: {type(e).__name__}: {e}")
                self.stats["errors"] += 1
                if self._wait_or_stop(1):
                    break

        log.info("主循环已退出")

    def _report_templates(self):
        loaded = {k: len(v) for k, v in self.store.templates.items()}
        log.info(f"模板加载情况: {loaded}")
        if self.store.missing:
            log.warn(f"缺失模板（相关功能会跳过）: {', '.join(self.store.missing)}")
            log.warn("请用 启动脚本.bat 选2 采集模板，或把截图发我处理")

    def _one_cycle(self):
        screen = self._capture()
        if screen is None:
            log.warn("截图失败，跳过本轮")
            if self._wait_or_stop(1):
                return
            return

        self.set_state(BotState.SCANNING)

        # --- 1. 宝箱识别与点击 ---
        chest_clicked = self._handle_chests(screen)
        self._idle_rounds = 0 if chest_clicked else self._idle_rounds + 1

        # --- 2. 合成检查：开箱后触发（此时确定在主界面）+ 定时兜底 ---
        now = time.time()
        time_due = now - self._last_synth_check >= config.SYNTH_CHECK_INTERVAL
        chest_due = (
            getattr(config, "SYNTH_AFTER_CHEST", True)
            and chest_clicked
            and now - self._last_synth_check >= getattr(config, "SYNTH_AFTER_CHEST_COOLDOWN", 12)
        )
        if time_due or chest_due:
            self._last_synth_check = now
            self._handle_synthesis()

        # --- 3. 轮询间隔 ---
        interval = (config.IDLE_LOOP_INTERVAL
                    if self._idle_rounds >= config.IDLE_ROUNDS_BEFORE_SLOW
                    else config.LOOP_INTERVAL)
        if self._wait_or_stop(interval):
            return

    def _handle_chests(self, screen):
        """识别并点击宝箱。特殊宝箱优先。"""
        # 特殊宝箱优先（价值通常更高）
        for key, stat_key in [
            ("chest_special", "chest_special"),
            ("chest_normal", "chest_normal"),
        ]:
            matches = vision.find_all(screen, self.store, key)
            if matches:
                self.set_state(BotState.OPENING_CHEST)
                best = max(matches, key=lambda m: m.score)
                log.info(f"检测到 {key}: {len(matches)} 个，最高置信度 {best.score:.2f}")
                self._save_debug(screen, key)
                if self._click_match(best, config.CHEST_CLICK_BUTTON):
                    self.stats[stat_key] += 1
                    self._report_stats()
                    log.success(f"开启{('特殊' if 'special' in key else '普通')}宝箱 +1")
                    self._wait_or_stop(config.ACTION_DELAY)
                return True
        return False

    def _prepare_main_screen(self):
        """唤菜单前归位：确保游戏窗口在前台且处于战斗条主界面。

        用户实测：游戏不在主界面时按 Tab 唤不出功能面板，导致合成检查失败。
        归位策略：置前窗口 -> ESC 关闭残留弹窗/面板 -> 可选点击主界面安全点。
        """
        if not getattr(config, "PREPARE_MAIN_BEFORE_MENU", True):
            return
        # 1) 置前：否则 Tab/点击会发给当前前台的其他程序
        if not window.focus_window(self.win):
            log.debug("游戏窗口置前未成功（Windows 前台限制），继续归位流程")
        # 2) ESC 清场：关掉可能残留的功能面板/关卡结算/魔方界面
        try:
            for _ in range(2):
                pyautogui.press("esc")
                time.sleep(0.15)
        except Exception as e:
            log.debug(f"归位 ESC 异常: {e}")
        # 3) 可选：点击主界面安全点，确保焦点落在游戏上
        point = getattr(config, "MAIN_SCREEN_CLICK_POINT", None)
        if point and len(point) >= 2:
            self._click(int(point[0]), int(point[1]))
            log.info(f"归位：点击主界面安全点 {tuple(point)}")
        time.sleep(getattr(config, "MAIN_RETURN_DELAY", 0.5))

    def _handle_synthesis(self):
        """打开魔方 -> 检测/合成 -> 关闭，回到战斗条。"""
        self.set_state(BotState.CHECKING_SYNTH)
        log.info("准备检查合成：先归位主界面，再打开魔方")

        # 关键：唤菜单前归位，避免非主界面/非前台时按 Tab 失败
        self._prepare_main_screen()

        # 打开魔方（Tab 展开功能面板 -> 点魔方图标）
        if not self._open_cube():
            # 打开失败时功能面板可能已展开，按ESC收尾，避免遮挡后续开箱
            self._close_overlay()
            return

        time.sleep(config.ACTION_DELAY * 2)
        screen = self._capture()
        if screen is None:
            log.warn("魔方界面截图失败")
            self._close_overlay()
            return
        self._save_debug(screen, "cube_open")

        # 检测合成条件 + 执行合成（当前用"一键"按钮代理，精确数量检测待补）
        did_synth = self._do_synthesis(screen)

        # 关闭魔方回到战斗条
        self._close_overlay()
        if did_synth:
            self.stats["synth"] += 1
            self._report_stats()

    def _open_cube(self):
        """
        打开魔方面板。
        实测流程：先按 Tab 展开功能面板 -> 面板里点黄色立方体魔方图标。
        魔方图标默认不在战斗条上，必须先按 Tab 唤起功能面板。
        """
        method = getattr(config, "OPEN_CUBE_METHOD", "icon")
        if method == "hotkey":
            try:
                pyautogui.press(config.OPEN_CUBE_HOTKEY)
                log.info(f"按热键 {config.OPEN_CUBE_HOTKEY} 打开魔方")
                return True
            except Exception as e:
                log.error(f"热键打开魔方失败: {e}")
                return False

        # 图标方式：先按 Tab 唤起功能面板，再点魔方图标
        menu_key = getattr(config, "MENU_HOTKEY", "tab")
        try:
            pyautogui.press(menu_key)
            log.info(f"按 {menu_key} 打开功能面板")
        except Exception as e:
            log.error(f"按菜单键失败: {e}")
        time.sleep(0.6)

        screen = self._capture()
        if screen is None:
            return False

        # 面板已开时魔方图标可能直接可见
        cube = vision.find_best(screen, self.store, "ui_cube_tab")
        if cube is None:
            log.warn("打开功能面板后仍未找到魔方图标")
            self._save_debug(screen, "cube_icon_missing")
            return False
        log.info(f"检测到魔方图标 置信度{cube.score:.2f}，点击打开魔方")
        return self._click_match(cube)

    def _do_synthesis(self, screen):
        """
        在魔方界面执行合成。
        当前策略：点"一键"自动填充 -> 点"合成"按钮。
        待补：精确检测同品质物品数量是否 >= 9（需按品质模板计数）。
        """
        if not self.store.has("ui_synth_button"):
            log.debug("缺合成按钮模板，跳过合成")
            return False

        # 一键填充（若有模板）
        if self.store.has("ui_onekey"):
            onekey = vision.find_best(screen, self.store, "ui_onekey")
            if onekey:
                log.info("点击‘一键’自动填充")
                self._click_match(onekey)
                time.sleep(config.ACTION_DELAY)
                screen = self._capture()

        synth = vision.find_best(screen, self.store, "ui_synth_button")
        if synth is None:
            log.debug("合成按钮不可见（物品可能不足9个）")
            return False

        # 关键：判断合成按钮是否高亮可用
        # 实测：灰色不可用饱和度≈12，蓝色高亮可用≈156，用饱和度最可靠
        brightness, saturation = vision.region_brightness(screen, synth)
        min_s = getattr(config, "SYNTH_BUTTON_SATURATION_MIN", 80)
        log.info(f"合成按钮 亮度={brightness:.1f} 饱和度={saturation:.1f} (可用阈值>{min_s})")
        if saturation < min_s:
            log.info("合成按钮为灰色（物品不足9个），本次不合成")
            return False

        self.set_state(BotState.SYNTHESIZING)
        log.info(f"合成按钮高亮，点击合成 置信度{synth.score:.2f}")
        if self._click_match(synth):
            log.success("完成一次合成")
            time.sleep(config.ACTION_DELAY)
            return True
        return False

    def _close_overlay(self):
        """按 ESC 关闭弹窗，回到战斗条。
        按 Tab 展开了功能面板 + 魔方界面可能叠加两层，按两次 ESC 确保都关掉。
        """
        try:
            pyautogui.press("esc")
            time.sleep(0.25)
            pyautogui.press("esc")
            time.sleep(0.25)
        except Exception:
            pass

    def _report_stats(self):
        elapsed = int(time.time() - (self.stats["start_time"] or time.time()))
        msg = (f"统计: 普通箱 {self.stats['chest_normal']} | "
               f"特殊箱 {self.stats['chest_special']} | "
               f"合成 {self.stats['synth']} | "
               f"错误 {self.stats['errors']} | 运行 {elapsed}s")
        log.info(msg)
        if self.gui:
            try:
                self.gui.on_stats(self.stats.copy())
            except Exception:
                pass
