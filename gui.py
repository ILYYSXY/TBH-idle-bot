# -*- coding: utf-8 -*-
"""
GUI 窗口：日志面板 + 控制面板。
- 实时彩色日志（ INFO绿 / WARN橙 / ERROR红 / SUCCESS蓝 ）
- 开始 / 暂停 / 停止 按钮
- 状态指示 + 运行统计
- 调试截图按钮（截当前窗口，方便给我看识别效果）
"""
import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import config
from bot_logger import LEVEL_COLOR, log


class BotGUI:
    def __init__(self, bot):
        self.bot = bot
        self.bot.gui = self
        self.root = tk.Tk()
        self.root.title("TBH 挂机脚本 - 控制台")
        self.root.geometry("880x620")
        self.root.minsize(720, 480)
        self.root.configure(bg="#f5f5f5")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._poll_log()

    def _build_ui(self):
        # ---- 标题栏 ----
        header = tk.Frame(self.root, bg="#263238", height=56)
        header.pack(fill="x")
        tk.Label(header, text="TBH 挂机脚本", font=("Microsoft YaHei", 16, "bold"),
                 fg="white", bg="#263238").pack(side="left", padx=16, pady=8)
        self.status_var = tk.StringVar(value="状态: 待机")
        self.status_label = tk.Label(header, textvariable=self.status_var,
                                     font=("Microsoft YaHei", 11), fg="#80cbc4", bg="#263238")
        self.status_label.pack(side="right", padx=16)

        # ---- 控制按钮区 ----
        ctrl = tk.Frame(self.root, bg="#f5f5f5", pady=10)
        ctrl.pack(fill="x", padx=12)
        self.btn_start = ttk.Button(ctrl, text="▶ 开始", width=12, command=self._on_start)
        self.btn_start.pack(side="left", padx=4)
        self.btn_pause = ttk.Button(ctrl, text="⏸ 暂停", width=12, command=self._on_pause, state="disabled")
        self.btn_pause.pack(side="left", padx=4)
        self.btn_stop = ttk.Button(ctrl, text="⏹ 停止", width=12, command=self._on_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=4)
        ttk.Separator(ctrl, orient="vertical").pack(side="left", fill="y", padx=12)
        ttk.Button(ctrl, text="📷 调试截图", width=14, command=self._on_screenshot).pack(side="left", padx=4)
        ttk.Button(ctrl, text="📂 打开日志", width=12, command=self._open_log).pack(side="left", padx=4)
        ttk.Button(ctrl, text="🧹 清屏", width=10, command=self._clear_log).pack(side="left", padx=4)

        # ---- 统计卡片 ----
        stats_frame = tk.LabelFrame(self.root, text="运行统计", font=("Microsoft YaHei", 10),
                                    bg="#f5f5f5", padx=10, pady=8)
        stats_frame.pack(fill="x", padx=12, pady=4)
        self.stat_vars = {}
        labels = [
            ("chest_normal", "普通宝箱"), ("chest_special", "特殊宝箱"),
            ("synth", "合成次数"), ("errors", "错误次数"), ("runtime", "运行时长"),
        ]
        for i, (key, text) in enumerate(labels):
            f = tk.Frame(stats_frame, bg="#f5f5f5")
            f.grid(row=0, column=i, padx=14, pady=4)
            tk.Label(f, text=text, font=("Microsoft YaHei", 9), fg="#666", bg="#f5f5f5").pack()
            v = tk.StringVar(value="0")
            tk.Label(f, textvariable=v, font=("Microsoft YaHei", 14, "bold"),
                     fg="#263238", bg="#f5f5f5").pack()
            self.stat_vars[key] = v

        # ---- 日志区 ----
        log_frame = tk.LabelFrame(self.root, text="实时日志", font=("Microsoft YaHei", 10),
                                  bg="#f5f5f5", padx=6, pady=6)
        log_frame.pack(fill="both", expand=True, padx=12, pady=6)
        self.text = tk.Text(log_frame, wrap="word", font=("Consolas", 10),
                            bg="#ffffff", fg="#222222", relief="flat")
        self.text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.text.yview)
        scroll.pack(side="right", fill="y")
        self.text.config(yscrollcommand=scroll.set)

        # 彩色标签
        for level, color in LEVEL_COLOR.items():
            self.text.tag_configure(level, foreground=color)
        self.text.tag_configure("TIME", foreground="#9e9e9e")

        # ---- 底部提示 ----
        tip = tk.Label(self.root,
                       text="提示：鼠标甩到屏幕左上角可紧急停止 | 先点“调试截图”确认识别框位置 | 模板说明见 templates/README.md",
                       font=("Microsoft YaHei", 9), fg="#888", bg="#f5f5f5", anchor="w")
        tip.pack(fill="x", padx=14, pady=(0, 8))

    # ---------- 按钮回调 ----------
    def _on_start(self):
        self.bot.start()
        self.btn_start.config(state="disabled")
        self.btn_pause.config(state="normal")
        self.btn_stop.config(state="normal")

    def _on_pause(self):
        self.bot.pause()
        self.btn_pause.config(text="▶ 继续" if self.bot.pause_event.is_set() else "⏸ 暂停")

    def _on_stop(self):
        self.bot.stop()
        self.btn_start.config(state="normal")
        self.btn_pause.config(state="disabled", text="⏸ 暂停")
        self.btn_stop.config(state="disabled")

    def _on_screenshot(self):
        """截一张当前游戏窗口+标注，保存到 debug_frames/。"""
        try:
            import cv2
            import vision
            import window
            w = window.find_game_window(verbose=False)
            screen, _ = window.capture_game(w)
            if screen is None:
                messagebox.showwarning("调试截图", "截图失败")
                return
            store = vision.TemplateStore().load_all()
            all_matches = []
            for key in config.TEMPLATES:
                all_matches.extend(vision.find_all(screen, store, key))
            marked = vision.draw_matches(screen, all_matches, color=(0, 0, 255))
            os.makedirs(os.path.join(config.BASE_DIR, "debug_frames"), exist_ok=True)
            path = os.path.join(config.BASE_DIR, "debug_frames", f"debug_{int(__import__('time').time())}.png")
            cv2.imwrite(path, marked)
            log.success(f"调试截图已保存: {path}")
            messagebox.showinfo("调试截图", f"已保存（{len(all_matches)} 个识别框）:\n{path}")
        except Exception as e:
            log.error(f"调试截图失败: {e}")
            messagebox.showerror("调试截图", str(e))

    def _open_log(self):
        try:
            os.startfile(config.LOG_FILE)
        except Exception as e:
            log.error(f"打开日志失败: {e}")

    def _clear_log(self):
        self.text.delete("1.0", "end")

    def _on_close(self):
        if self.bot.is_running():
            if not messagebox.askyesno("退出", "脚本仍在运行，确定退出吗？"):
                return
            self.bot.stop()
        self.root.destroy()

    # ---------- 供 bot 回调 ----------
    def on_state(self, state):
        def task():
            self.status_var.set(f"状态: {state}")
            color = "#80cbc4" if state != "异常" else "#ff8a80"
            self.status_label.config(fg=color)
        self.root.after(0, task)

    def on_stats(self, stats):
        def task():
            for k in ("chest_normal", "chest_special", "synth", "errors"):
                self.stat_vars[k].set(str(stats.get(k, 0)))
            st = stats.get("start_time")
            if st:
                import time
                sec = int(time.time() - st)
                self.stat_vars["runtime"].set(f"{sec // 60}m{sec % 60}s")
        self.root.after(0, task)

    # ---------- 日志轮询 ----------
    def _poll_log(self):
        n = 0
        while n < 50:
            item = log.get_nowait()
            if item is None:
                break
            level, line = item
            self.text.insert("end", line + "\n", level)
            n += 1
        if n:
            # 限制行数
            count = int(self.text.index("end-1c").split(".")[0])
            if count > config.GUI_MAX_LINES:
                self.text.delete("1.0", f"{count - config.GUI_MAX_LINES}.0")
            self.text.see("end")
        self.root.after(100, self._poll_log)

    def run(self):
        log.info("GUI 已就绪。先点“▶ 开始”运行脚本。")
        self.root.mainloop()
