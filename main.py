# -*- coding: utf-8 -*-
"""
TBH: 塔斯克巴·英雄 挂机脚本 - 入口

用法:
    python main.py          # 启动带 GUI 的完整版
    python main.py --check  # 只做环境自检，不开 GUI
"""
import sys

from bot_logger import log


def check_env():
    """环境自检：依赖、窗口、模板。"""
    log.info("=== 环境自检 ===")
    ok = True

    deps = [
        ("cv2", "opencv-python"),
        ("pyautogui", "PyAutoGUI"),
        ("win32gui", "pywin32"),
        ("PIL", "Pillow"),
        ("numpy", "numpy"),
    ]
    for mod, pkg in deps:
        try:
            __import__(mod)
            log.success(f"依赖 {pkg} OK")
        except ImportError:
            log.error(f"缺少 {pkg}，请运行: python -m pip install {pkg}")
            ok = False

    if ok:
        import window
        w = window.find_game_window()
        if w:
            log.success(f"游戏窗口已找到: {w.title} ({w.width}x{w.height})")
        else:
            log.warn("当前没检测到游戏窗口（游戏还没开？），不影响启动脚本")

        import vision
        store = vision.TemplateStore().load_all()
        for name, imgs in store.templates.items():
            log.info(f"模板 {name}: {len(imgs)} 张")
        if store.missing:
            log.warn(f"缺失模板: {', '.join(store.missing)}")
            log.warn("模板放入后识别功能才会启用，详见 templates/README.md")

    log.info("=== 自检结束 ===")
    return ok


def main():
    if "--check" in sys.argv:
        check_env()
        return

    # 先自检依赖，缺就不启动 GUI
    if not check_env():
        print("\n依赖未装齐，请先运行：python -m pip install -r requirements.txt")
        return

    from bot import TBHBot
    from gui import BotGUI

    bot = TBHBot()
    app = BotGUI(bot)
    app.run()


if __name__ == "__main__":
    main()
