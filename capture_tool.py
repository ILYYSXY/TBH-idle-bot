# -*- coding: utf-8 -*-
"""
模板采集工具：交互式框选游戏元素，自动保存为模板图。

运行方式（推荐双击 run_capture.bat，或直接 python capture_tool.py）：

快捷键：
  鼠标拖拽       框选目标
  Enter         确认保存当前框选
  R             清除当前框选重来
  N             重新截取当前屏幕（把游戏露出来后再按 N）
  Q / ESC       退出采集
"""
import os

import cv2
import numpy as np

import config
import window

# 元素名 -> (保存路径, 说明)
TARGETS = {
    "chest_normal":    ("chests/chest_normal.png",    "普通宝箱图标（战斗条里可点击的那个）"),
    "chest_special":   ("chests/chest_special.png",   "特殊宝箱图标"),
    "ui_cube_tab":     ("ui/cube_tab.png",            "魔方图标（底部功能栏）"),
    "ui_synth_button": ("ui/synth_button.png",        "“合成”按钮"),
    "ui_onekey":       ("ui/onekey.png",              "“一键”自动填充按钮"),
    "item_white":      ("items/item_white.png",       "白色品质物品图标"),
    "item_green":      ("items/item_green.png",       "绿色品质物品图标"),
    "item_blue":       ("items/item_blue.png",        "蓝色品质物品图标"),
}

MAX_DISPLAY_W = 1600   # 显示缩放上限


def grab_screen():
    """截取当前屏幕，返回原始 BGR 图。"""
    w = window.find_game_window(verbose=False)
    img, _ = window.capture_game(w)
    return img


def select_roi_interactive(get_frame, title):
    """
    交互式框选。get_frame() 每次返回原始截图。
    返回 (裁剪图, 原始截图) 或 (None, None)。
    """
    state = {"pt1": None, "pt2": None, "cancel": False}
    win_name = "Capture - " + title + "  [Drag: select | Enter: save | R: reset | N: rescreen | Q: quit]"

    # 初始截图 + 缩放比例
    orig = get_frame()
    if orig is None:
        return None, None
    scale = min(1.0, MAX_DISPLAY_W / orig.shape[1])

    def on_mouse(event, x, y, flags, _):
        if event == cv2.EVENT_LBUTTONDOWN:
            state["pt1"] = (x, y); state["pt2"] = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and flags & cv2.EVENT_FLAG_LBUTTON:
            state["pt2"] = (x, y)
        elif event == cv2.EVENT_LBUTTONUP:
            state["pt2"] = (x, y)

    cv2.namedWindow(win_name, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(win_name, on_mouse)

    print(f"\n[采集] {title}")
    print("  拖拽框选 -> Enter 保存 | R 重选 | N 重新截图 | Q 退出")

    while True:
        small = cv2.resize(orig, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        display = small.copy()
        p1, p2 = state["pt1"], state["pt2"]
        if p1 and p2:
            cv2.rectangle(display, p1, p2, (0, 0, 255), 2)
            cv2.putText(display, f"{abs(p2[0]-p1[0])}x{abs(p2[1]-p1[1])}",
                        (p1[0], max(20, p1[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 0, 255), 2)
        cv2.imshow(win_name, display)
        key = cv2.waitKey(30) & 0xFF
        if key == 13:  # Enter
            if p1 and p2 and abs(p2[0]-p1[0]) > 3 and abs(p2[1]-p1[1]) > 3:
                # 显示坐标 -> 原始坐标
                x1 = int(min(p1[0], p2[0]) / scale)
                y1 = int(min(p1[1], p2[1]) / scale)
                x2 = int(max(p1[0], p2[0]) / scale)
                y2 = int(max(p1[1], p2[1]) / scale)
                cv2.destroyWindow(win_name)
                return orig[y1:y2, x1:x2], orig
            else:
                print("  [提示] 框太小或没框，请重新框选")
        elif key == ord("r") or key == ord("R"):
            state["pt1"] = state["pt2"] = None
        elif key == ord("n") or key == ord("N"):
            fresh = get_frame()
            if fresh is not None:
                orig = fresh
                scale = min(1.0, MAX_DISPLAY_W / orig.shape[1])
                state["pt1"] = state["pt2"] = None
                print("  [已重新截图]")
        elif key in (ord("q"), ord("Q"), 27):
            state["cancel"] = True
            break

    cv2.destroyWindow(win_name)
    return None, None


def main():
    print("=" * 62)
    print(" TBH 模板采集工具")
    print("=" * 62)
    print("准备：让游戏画面（战斗条/魔方/背包）出现在屏幕上，别被遮挡。\n")

    if window.find_game_window(verbose=False) is None:
        print("[错误] 没找到游戏窗口，请先启动 TBH 游戏")
        input("按回车退出...")
        return

    print("可选采集目标：")
    keys = list(TARGETS.keys())
    for i, key in enumerate(keys, 1):
        rel, desc = TARGETS[key]
        exists = "[已有]" if os.path.isfile(os.path.join(config.TEMPLATE_DIR, rel)) else "      "
        print(f"  {i}. {key:16s} {exists} {desc}")
    print("  0. 退出\n")

    choice = input("输入编号采集（多个用逗号分隔，如 1,2；直接回车=采集全部未完成的）: ").strip()
    if choice == "0":
        return
    if choice == "":
        todo = [k for k in keys
                if not os.path.isfile(os.path.join(config.TEMPLATE_DIR, TARGETS[k][0]))]
    else:
        todo = []
        for part in choice.split(","):
            try:
                todo.append(keys[int(part.strip()) - 1])
            except (ValueError, IndexError):
                pass
    if not todo:
        print("没有需要采集的目标。")
        input("按回车退出...")
        return

    for key in todo:
        rel, desc = TARGETS[key]
        crop, _ = select_roi_interactive(grab_screen, desc)
        if crop is None:
            print(f"[跳过] {key}")
            continue
        save_path = os.path.join(config.TEMPLATE_DIR, rel)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        # 用 PIL 保存，兼容中文/空格路径（cv2.imwrite 写不了中文路径）
        from PIL import Image
        Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)).save(save_path)
        print(f"[保存] {save_path}  尺寸 {crop.shape[1]}x{crop.shape[0]}")

    print("\n[完成] 模板已保存。运行 run_bot.bat 启动脚本，点“调试截图”验证识别效果。")
    input("按回车退出...")


if __name__ == "__main__":
    main()
