"""对运行中的前端做端到端截图验证（需先启动 Next dev + FastAPI）。"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})

        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1800)  # 等客户端拉取日报/榜单渲染
        page.screenshot(path="/tmp/ps_1_home.png")
        print("首屏已截图")

        items = page.locator("aside ol li button")
        count = items.count()
        print("左栏条目数:", count)
        if count >= 2:
            items.nth(1).click()
            page.wait_for_timeout(2800)  # 详情 + 正文加载
            page.screenshot(path="/tmp/ps_2_reader.png")
            print("阅读器已截图")

        textarea = page.locator("textarea")
        if textarea.count() > 0:
            textarea.fill("这篇论文的核心方法和创新点是什么？")
            page.locator("button:has-text('发送')").click()
            page.wait_for_timeout(4500)  # 等 SSE 流式（抽取式较快）
            page.screenshot(path="/tmp/ps_3_chat.png")
            print("问答已截图")

        browser.close()
        print("DONE")


if __name__ == "__main__":
    main()
