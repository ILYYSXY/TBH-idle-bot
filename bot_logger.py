# -*- coding: utf-8 -*-
"""
日志模块：线程安全地写文件 + 把日志推送给 GUI 窗口。
所有模块统一用 log.info() / log.warn() / log.error()，不要直接 print。
"""
import datetime
import os
import queue
import threading

import config

LEVEL_COLOR = {
    "INFO": "#2e7d32",    # 绿
    "WARN": "#e65100",    # 橙
    "ERROR": "#c62828",   # 红
    "DEBUG": "#616161",   # 灰
    "SUCCESS": "#1565c0", # 蓝
}


class BotLogger:
    def __init__(self):
        self.queue = queue.Queue()       # GUI 消费
        self._lock = threading.Lock()
        os.makedirs(config.LOG_DIR, exist_ok=True)

    def _write(self, level, msg):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] [{level}] {msg}"
        with self._lock:
            try:
                with open(config.LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
                    self._trim_file(f)
            except Exception:
                pass
        self.queue.put((level, line))
        # 同时打印到控制台，方便无 GUI 调试
        try:
            print(line)
        except Exception:
            pass

    def _trim_file(self, _f):
        """日志超过上限时截断（简单实现：按行数）。"""
        try:
            with open(config.LOG_FILE, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > config.LOG_MAX_LINES:
                with open(config.LOG_FILE, "w", encoding="utf-8") as f:
                    f.writelines(lines[-config.LOG_MAX_LINES:])
        except Exception:
            pass

    def info(self, msg):    self._write("INFO", msg)
    def warn(self, msg):    self._write("WARN", msg)
    def error(self, msg):   self._write("ERROR", msg)
    def debug(self, msg):   self._write("DEBUG", msg)
    def success(self, msg): self._write("SUCCESS", msg)

    def get_nowait(self):
        """GUI 轮询用：取一条日志，没有返回 None。"""
        try:
            return self.queue.get_nowait()
        except queue.Empty:
            return None


# 全局单例
log = BotLogger()
