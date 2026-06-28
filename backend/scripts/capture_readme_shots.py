#!/usr/bin/env python3
"""为 README 抓取界面截图（→ docs/screenshots/）。需先启动 web :3000 + api :8077。

隐私保护：截图前临时把「显式兴趣」与 Top5 的「对我的影响」换成中性文本，
截完精确恢复，并清理本次截图产生的反馈事件，保持真实画像与数据干净。
"""
from __future__ import annotations

import os
import sys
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
OUT = Path(_BACKEND_DIR).parent / "docs" / "screenshots"

_NEUTRAL_INTERESTS = (
    "LLM 应用全链路研究：意图分类、RAG 与记忆检索、Query 改写、Prompt 工程、评测体系搭建。\n\n"
    "关注 Agent 与多智能体架构、大模型微调与推理优化。\n\n"
    "习惯把前沿论文的方法与可外推的应用场景写成深度解读。"
)


def _neutral_impact(orig: Impact) -> Impact:
    return Impact(
        relevance_reason="与你关注的 LLM / Agent / RAG 等方向高度相关，其方法、结论与评测思路值得借鉴。",
        takeaways=("参考其方法设计与关键结论", "关注可外推到自身研究/产品场景的部分"),
        action="点开阅读器细看要点，必要时用右侧「随文问询」深入。",
        relevance_score=orig.relevance_score,
        model=orig.model,
    )


def main() -> None:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    cfg = Config.load(".env")
    store = Store(cfg.get("DB_URL"))

    # 备份并中性化：兴趣文本 + Top5 的 impact
    real_interests = requests.get(f"{API}/api/profile", timeout=15).json().get("interests", "")
    digest = requests.get(f"{API}/api/digests/latest", timeout=15).json()
    pids = [e["id"] for e in digest.get("entries", [])]
    orig_impacts = {pid: store.get_impact(pid) for pid in pids}

    try:
        for pid, imp in orig_impacts.items():
            if imp is not None:
                store.save_impact(pid, _neutral_impact(imp))
        requests.put(f"{API}/api/profile/interests", json={"text": _NEUTRAL_INTERESTS}, timeout=120)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=2)
            try:
                page.goto(BASE, wait_until="networkidle")
                page.wait_for_timeout(2500)

                yuanwen = page.get_by_role("button", name="原文")  # 避免正文机翻 loading 态
                if yuanwen.count() > 0:
                    yuanwen.first.click()
                    page.wait_for_timeout(1500)

                page.screenshot(path=str(OUT / "home.png"))
                print("✓ home.png")

                section = page.locator("section")
                if section.count() > 0:
                    section.first.screenshot(path=str(OUT / "reader.png"))
                    print("✓ reader.png")

                ta = page.locator("textarea")
                if ta.count() > 0:
                    ta.first.fill("这篇论文的核心方法和创新点是什么？")
                    page.get_by_role("button", name="发送").click()
                    page.wait_for_timeout(18000)  # 等 SSE 流式答完（v4-pro 推理较慢）
                    page.screenshot(path=str(OUT / "chat.png"))
                    print("✓ chat.png")

                page.get_by_role("button", name="⚙ 画像").click()
                page.wait_for_timeout(1200)
                modal = page.locator(".max-w-2xl")
                if modal.count() > 0:
                    modal.first.screenshot(path=str(OUT / "profile.png"))
                    print("✓ profile.png")
            finally:
                browser.close()
    finally:
        # 精确恢复 impact + 兴趣，并清理截图期反馈
        for pid, imp in orig_impacts.items():
            if imp is not None:
                store.save_impact(pid, imp)
        if real_interests:
            requests.put(f"{API}/api/profile/interests", json={"text": real_interests}, timeout=120)
        n = store._conn.execute("DELETE FROM feedback_events").rowcount
        store._conn.commit()
        store.close()
        requests.post(f"{API}/api/profile/rebuild", timeout=120)
        print(f"已恢复真实画像与 impact，清理 {n} 条截图期反馈。截图目录：{OUT}")


if __name__ == "__main__":
    main()
