# -*- coding: utf-8 -*-
"""Xianyu auto-promotion: daily refresh + simulate activity"""

import asyncio, random, time, json
from pathlib import Path
from playwright.async_api import async_playwright

class XianyuPromoter:
    def __init__(self, headless=True):
        self.headless = headless
        self.page = None
        self.browser = None

    async def start_browser(self):
        p = await async_playwright().start()
        self.browser = await p.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox"]
        )
        ctx = await self.browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            locale="zh-CN"
        )
        cookie_file = Path(__file__).parent / "xianyu_cookies.json"
        if cookie_file.exists():
            with open(cookie_file) as f:
                await ctx.add_cookies(json.load(f))
        self.page = await ctx.new_page()

    async def daily_refresh(self):
        """Refresh all listings (one-click refresh)"""
        print("[*] Starting daily refresh...")
        await self.page.goto("https://www.goofish.com", timeout=30000)
        await asyncio.sleep(3)

        # Go to "My Listings"
        await self.page.goto("https://www.goofish.com/profile", timeout=15000)
        await asyncio.sleep(3)

        # Find and click "Refresh All" or individual refresh buttons
        try:
            # Try "one-click refresh" button
            refresh_btn = await self.page.query_selector(
                'text=一键擦亮, text=擦亮, text=刷新, .refresh-all, [class*=refresh]'
            )
            if refresh_btn:
                await refresh_btn.click()
                print("  [OK] One-click refresh done")
                await asyncio.sleep(2)
                return True
        except:
            pass

        # Fallback: refresh items one by one
        items = await self.page.query_selector_all('.item-card, .listing-item, [class*=item]')
        count = 0
        for item in items:
            try:
                btn = await item.query_selector('text=擦亮, text=刷新, .refresh-btn')
                if btn:
                    await btn.click()
                    count += 1
                    await asyncio.sleep(random.uniform(1, 2))
            except:
                continue
        print(f"  [OK] Refreshed {count} items")

    async def simulate_activity(self, duration_minutes=5):
        """Browse and interact to look like an active user"""
        print(f"[*] Simulating activity for {duration_minutes} min...")
        await self.page.goto("https://www.goofish.com", timeout=15000)
        await asyncio.sleep(2)

        end_time = time.time() + duration_minutes * 60

        while time.time() < end_time:
            action = random.choice(["scroll", "browse", "search", "like"])

            if action == "scroll":
                await self.page.evaluate(f"window.scrollBy(0, {random.randint(300, 800)})")
                await asyncio.sleep(random.uniform(2, 5))

            elif action == "browse":
                items = await self.page.query_selector_all("a[href*='item']")
                if items:
                    item = random.choice(items)
                    href = await item.get_attribute("href")
                    if href:
                        await self.page.goto(href, timeout=10000)
                        await asyncio.sleep(random.uniform(5, 15))
                        await self.page.evaluate(f"window.scrollBy(0, {random.randint(200, 600)})")
                        await asyncio.sleep(random.uniform(3, 8))
                        await self.page.go_back()

            elif action == "search":
                keywords = ["手机壳", "二手书", "耳机", "充电宝", "衣服", "鞋子", "手表", "背包"]
                kw = random.choice(keywords)
                search_input = await self.page.query_selector("input[type=search], input[placeholder*=搜索]")
                if search_input:
                    await search_input.fill(kw)
                    await self.page.keyboard.press("Enter")
                    await asyncio.sleep(random.uniform(5, 10))
                    await self.page.evaluate(f"window.scrollBy(0, {random.randint(300, 600)})")
                    await asyncio.sleep(random.uniform(3, 6))

            elif action == "like":
                like_btns = await self.page.query_selector_all('[class*=like], [class*=favorite], .like-btn')
                for btn in like_btns[:random.randint(1, 3)]:
                    try:
                        await btn.click()
                        await asyncio.sleep(random.uniform(0.5, 1))
                    except:
                        pass

            await asyncio.sleep(random.uniform(5, 10))

        print("  [OK] Activity simulation done")

    async def run_daily(self):
        """Run daily promotion routine"""
        print("=" * 40)
        print(f"[*] Daily promotion started")
        print("=" * 40)
        await self.start_browser()
        await self.daily_refresh()
        await self.simulate_activity(duration_minutes=random.randint(3, 8))
        await self.browser.close()
        print("[OK] Daily promotion complete")

async def main():
    promoter = XianyuPromoter(headless=False)
    await promoter.run_daily()

if __name__ == "__main__":
    asyncio.run(main())
