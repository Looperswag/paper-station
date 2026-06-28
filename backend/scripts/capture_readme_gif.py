#!/usr/bin/env python3
"""录制一段交互演示并转成 GIF（→ docs/screenshots/demo.gif）。需 web :3000 + api :8077。

流程：浏览榜单 → ♥喜欢调教画像 → 打开画像编辑器 → 随文提问流式回答。
隐私同 capture_readme_shots：临时中性化兴趣与「对我的影响」，截完精确恢复并清理反馈。
依赖 ffmpeg（webm → 调色板 GIF）。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)
os.chdir(_BACKEND_DIR)

from app.models.paper import Impact  # noqa: E402
from app.persistence.store import Store  # noqa: E402
from app.utils.config import Config  # noqa: E402

BASE = "http://localhost:3000"
API = "http://127.0.0.1:8077"
OUT = Path(_BACKEND_DIR).parent / "docs" / "screenshots" / "demo.gif"
W, H, FPS, GIF_W = 1280, 800, 9, 800

_NEUTRAL_INTERESTS = (
    "LLM 应用全链路研究：意图分类、RAG 与记忆检索、Query 改写、Prompt 工程、评测体系搭建。\n\n"
    "关注 Agent 与多智能体架构、大模型微调与推理优化。\n\n"
    "习惯把前沿论文的方法与可外推的应用场景写成深度解读。"
)


def _neutral_impact(o: Impact) -> Impact:
    return Impact(
        relevance_reason="与你关注的 LLM / Agent / RAG 等方向高度相关，其方法、结论与评测思路值得借鉴。",
        takeaways=("参考其方法设计与关键结论", "关注可外推到自身研究/产品场景的部分"),
        action="点开阅读器细看要点，必要时用右侧「随文问询」深入。",
        relevance_score=o.relevance_score, model=o.model,
    )


def _drive(page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_timeout(1500)
    yw = page.get_by_role("button", name="原文")  # 切原文，免机翻 loading
    if yw.count():
        yw.first.click(); page.wait_for_timeout(800)
    items = page.locator("aside ol li button")
    if items.count() > 1:
        items.nth(1).click(); page.wait_for_timeout(1300)  # 浏览第 2 篇
    like = page.get_by_role("button", name="♥ 喜欢")
    if like.count():
        like.first.click(); page.wait_for_timeout(1200)  # ♥ 调教画像
    ta = page.locator("textarea")
    if ta.count():
        ta.first.click()
        page.keyboard.type("这篇的核心方法和创新点是什么？", delay=35)  # 可见打字
        page.wait_for_timeout(300)
        page.get_by_role("button", name="发送").click()
        page.wait_for_timeout(4500)  # 流式回答（展示交互）
    page.get_by_role("button", name="⚙ 画像").click()  # 以画像编辑器收尾
    page.wait_for_timeout(2000)


def _to_gif(webm: str) -> None:
    palette = str(Path(tempfile.gettempdir()) / "ps_palette.png")
    vf = f"fps={FPS},scale={GIF_W}:-1:flags=lanczos"
    subprocess.run(["ffmpeg", "-y", "-ss", "0.8", "-i", webm, "-vf", f"{vf},palettegen=stats_mode=diff",
                    palette], check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-ss", "0.8", "-i", webm, "-i", palette,
                    "-lavfi", f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3",
                    str(OUT)], check=True, capture_output=True)


def main() -> None:
    from playwright.sync_api import sync_playwright

    OUT.parent.mkdir(parents=True, exist_ok=True)
    cfg = Config.load(".env")
    store = Store(cfg.get("DB_URL"))
    real = requests.get(f"{API}/api/profile", timeout=15).json().get("interests", "")
    pids = [e["id"] for e in requests.get(f"{API}/api/digests/latest", timeout=15).json().get("entries", [])]
    orig = {pid: store.get_impact(pid) for pid in pids}

    try:
        for pid, imp in orig.items():
            if imp is not None:
                store.save_impact(pid, _neutral_impact(imp))
        requests.put(f"{API}/api/profile/interests", json={"text": _NEUTRAL_INTERESTS}, timeout=120)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            with tempfile.TemporaryDirectory() as vdir:
                context = browser.new_context(
                    viewport={"width": W, "height": H},
                    record_video_dir=vdir, record_video_size={"width": W, "height": H},
                )
                page = context.new_page()
                try:
                    _drive(page)
                finally:
                    video = page.video
                    context.close()  # 落盘 webm
                    _to_gif(video.path())
            browser.close()
        print(f"✓ {OUT}")
    finally:
        for pid, imp in orig.items():
            if imp is not None:
                store.save_impact(pid, imp)
        if real:
            requests.put(f"{API}/api/profile/interests", json={"text": real}, timeout=120)
        n = store._conn.execute("DELETE FROM feedback_events").rowcount
        store._conn.commit(); store.close()
        requests.post(f"{API}/api/profile/rebuild", timeout=120)
        print(f"已恢复真实画像与 impact，清理 {n} 条演示期反馈。")


if __name__ == "__main__":
    main()
