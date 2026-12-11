# -*- coding: utf-8 -*-
"""
视觉识别模块：基于 OpenCV 模板匹配。

功能：
1. 加载模板（支持同一目标多张图，自动加载 xxx.png / xxx_2.png / xxx_3.png）
2. 在截图中查找模板位置，返回所有命中（带置信度）
3. NMS 合并重叠框，避免同一个宝箱被重复点击
4. 模板缺失自检，不崩溃，只报告
"""
import glob
import os

import cv2
import numpy as np

def imread_unicode(path, flags=cv2.IMREAD_COLOR):
    """用 PIL 读取图片再转 BGR，兼容中文/空格路径（cv2.imread 读不了中文路径）。"""
    try:
        from PIL import Image
        pil = Image.open(path)
        arr = np.array(pil)
        if arr.ndim == 2:                       # 灰度
            return cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
        if arr.shape[2] == 4:                   # 带透明通道
            return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    except Exception:
        return None


import config

_METHOD_MAP = {
    "TM_CCOEFF_NORMED": cv2.TM_CCOEFF_NORMED,
    "TM_CCORR_NORMED": cv2.TM_CCORR_NORMED,
    "TM_SQDIFF_NORMED": cv2.TM_SQDIFF_NORMED,
}


class TemplateStore:
    """模板仓库：一次性加载所有模板图，缓存到内存。"""

    def __init__(self):
        self.templates = {}   # name -> list of (np.array, path)
        self.missing = []     # 缺失的模板名

    def load_all(self):
        self.templates.clear()
        self.missing.clear()
        method = _METHOD_MAP.get(config.MATCH_METHOD, cv2.TM_CCOEFF_NORMED)

        for name, rel in config.TEMPLATES.items():
            base = os.path.join(config.TEMPLATE_DIR, rel)
            stem, ext = os.path.splitext(base)
            # 主图 + _2 / _3 ... 变体
            paths = [base] + sorted(glob.glob(stem + "_*" + ext))
            loaded = []
            for p in paths:
                if not os.path.isfile(p):
                    continue
                img = imread_unicode(p, cv2.IMREAD_COLOR)
                if img is None:
                    continue
                loaded.append((img, os.path.basename(p)))
            if loaded:
                self.templates[name] = loaded
            else:
                self.missing.append(name)
        return self

    def has(self, name):
        return name in self.templates and len(self.templates[name]) > 0


class MatchResult:
    __slots__ = ("x", "y", "w", "h", "score", "template_name", "template_file")

    def __init__(self, x, y, w, h, score, template_name, template_file):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.score = score
        self.template_name = template_name
        self.template_file = template_file

    @property
    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    def __repr__(self):
        return (f"<Match {self.template_name} [{self.template_file}] "
                f"center={self.center} score={self.score:.3f}>")


def _nms(boxes, threshold_score, min_dist):
    """
    非极大值抑制：按分数排序，抑制中心点距离过近的重复框。
    boxes: list of (cx, cy, x, y, w, h, score, tname, tfile)
    """
    boxes = sorted(boxes, key=lambda b: b[6], reverse=True)
    kept = []
    for b in boxes:
        cx, cy = b[0], b[1]
        too_close = False
        for k in kept:
            if abs(cx - k[0]) <= min_dist and abs(cy - k[1]) <= min_dist:
                too_close = True
                break
        if not too_close:
            kept.append(b)
    return kept


def find_all(screen, store, name, threshold=None):
    """
    在 screen 中查找名为 name 的模板，返回所有命中（已 NMS 合并）。
    threshold: 覆盖全局阈值；None 则用 config 默认值。
    """
    if screen is None or not store.has(name):
        return []
    if threshold is None:
        if "synth_button" in name:
            # 合成按钮有灰色/高亮两种状态，外观差异大，阈值要低才能都匹配到；
            # 是否可合成改用饱和度检测(SYNTH_BUTTON_SATURATION_MIN)判断
            threshold = getattr(config, "MATCH_THRESHOLD_SYNTH", 0.72)
        elif "cube_tab" in name:
            # 魔方图标在不同面板/缩放下实测约0.82，比一般UI低，单独放低阈值
            threshold = getattr(config, "MATCH_THRESHOLD_CUBE", 0.78)
        elif "special" in name:
            threshold = getattr(config, "MATCH_THRESHOLD_SPECIAL", 0.88)
        elif name.startswith("ui_"):
            threshold = getattr(config, "MATCH_THRESHOLD_UI", 0.90)
        else:
            threshold = config.MATCH_THRESHOLD

    method = _METHOD_MAP.get(config.MATCH_METHOD, cv2.TM_CCOEFF_NORMED)
    raw = []

    for img, tfile in store.templates[name]:
        th, tw = img.shape[:2]
        sh, sw = screen.shape[:2]
        if tw > sw or th > sh:
            # 模板比屏幕还大，缩放模板再匹配（兼容缩放后的窗口）
            scale = min(sw / tw, sh / th) * 0.98
            img = cv2.resize(img, (int(tw * scale), int(th * scale)))
            th, tw = img.shape[:2]

        try:
            res = cv2.matchTemplate(screen, img, method)
        except Exception:
            continue

        if method in (cv2.TM_SQDIFF_NORMED,):
            # SQDIFF 越小越好
            ys, xs = np.where(res <= (1.0 - threshold))
            scores = 1.0 - res[ys, xs]
            valid = scores >= threshold
            ys, xs, scores = ys[valid], xs[valid], scores[valid]
        else:
            ys, xs = np.where(res >= threshold)
            scores = res[ys, xs]

        for y, x, s in zip(ys, xs, scores):
            cx, cy = int(x + tw / 2), int(y + th / 2)
            raw.append((cx, cy, int(x), int(y), tw, th, float(s), name, tfile))

    if not raw:
        return []

    kept = _nms(raw, threshold, config.NMS_DISTANCE)
    return [MatchResult(b[2], b[3], b[4], b[5], b[6], b[7], b[8]) for b in kept]


def find_best(screen, store, name, threshold=None):
    """只返回置信度最高的一个命中，没有则返回 None。"""
    matches = find_all(screen, store, name, threshold)
    if not matches:
        return None
    return max(matches, key=lambda m: m.score)


def region_brightness(screen, match, inset=0.15):
    """
    计算匹配区域内的亮度均值（0~255），用于判断按钮是否高亮可用。
    inset: 内缩比例，避开边框，只看按钮主体。
    返回 (brightness, saturation)。
    """
    if screen is None or match is None:
        return 0.0, 0.0
    dx = int(match.w * inset)
    dy = int(match.h * inset)
    x1, y1 = match.x + dx, match.y + dy
    x2, y2 = match.x + match.w - dx, match.y + match.h - dy
    if x2 <= x1 or y2 <= y1:
        return 0.0, 0.0
    roi = screen[y1:y2, x1:x2]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    return float(hsv[:, :, 2].mean()), float(hsv[:, :, 1].mean())


def draw_matches(screen, matches, color=(0, 0, 255)):
    """在截图上画出匹配框（调试用）。"""
    if screen is None:
        return None
    out = screen.copy()
    for m in matches:
        cv2.rectangle(out, (m.x, m.y), (m.x + m.w, m.y + m.h), color, 2)
        cv2.putText(out, f"{m.score:.2f}", (m.x, max(0, m.y - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    return out


if __name__ == "__main__":
    store = TemplateStore().load_all()
    print("已加载模板:", {k: len(v) for k, v in store.templates.items()})
    print("缺失模板:", store.missing)
