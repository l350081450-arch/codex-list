# -*- coding: utf-8 -*-
"""Xianyu AI bot - monitor messages, auto-reply, auto-deliver"""

import os, sys, json, time, asyncio, random
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).parent))
from xianyu_orders import init_db, create_order, update_order, log_chat, get_chat_history
from xianyu_ai import AIChat

XIANYU_URL = "https://www.goofish.com"
XIANYU_LOGIN = "https://login.taobao.com/member/login.jhtml"

class XianyuBot:
    def __init__(self, config):
        self.config = config
        self.ai_url = config.get("ai", {}).get("api_url", "")
        self.ai_key = config.get("ai", {}).get("api_key", "")
        self.country = config.get("5sim", {}).get("country", "england")
        self.ai = AIChat(api_key=self.ai_key, api_url=self.ai_url)
        self.page = None
        self.browser = None
        self.headless = config.get("xianyu", {}).get("headless", False)
        self._replied = set()  # track buyers already auto-replied

    async def start_browser(self):
        p = await async_playwright().start()
        self.browser = await p.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
        )
        context = await self.browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            locale="zh-CN"
        )
        # Load saved cookies if exists
        cookie_file = Path(__file__).parent / "xianyu_cookies.json"
        if cookie_file.exists():
            with open(cookie_file) as f:
                cookies = json.load(f)
            await context.add_cookies(cookies)

        self.page = await context.new_page()

    async def login_check(self):
        """Check if logged in, prompt if not"""
        cookie_file = Path(__file__).parent / "xianyu_cookies.json"

        await self.page.goto("https://www.goofish.com", timeout=30000)
        await asyncio.sleep(5)

        if "login" in self.page.url.lower():
            print("[X] Not logged in! Please login manually...")
            await self.page.wait_for_function(
                "() => !window.location.href.includes(\"login\")",
                timeout=300000
            )
            await asyncio.sleep(3)
        else:
            print("[OK] Already logged in")

        # Save cookies always
        cookies = await self.page.context.cookies()
        with open(cookie_file, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print("[OK] Cookies saved")
        print("[*] Starting message monitor...")

        while True:
            try:
                # Check for new messages
                new_msgs = await self._check_new_messages()
                for msg in new_msgs:
                    await self._handle_message(msg)

                # Process pending paid orders
                await self._process_paid_orders()

                await asyncio.sleep(5)

            except Exception as e:
                msg = str(e)
                print(f"[!] Monitor error: {msg[:80]}")
                if "closed" in msg.lower() or "target" in msg.lower():
                    print("[X] Browser closed, stopping...")
                    break
                await asyncio.sleep(10)

    async def _check_new_messages(self):
        """Check for new messages - read list, reply in-chat, return to list"""
        try:
            if "im" not in self.page.url:
                await self.page.goto("https://www.goofish.com/im", timeout=15000)
                await asyncio.sleep(3)

            items = await self.page.query_selector_all("[class*=conversation]")
            print(f"  [D] Found {len(items)} conversations")
            if not items:
                return []

            # Collect candidates
            candidates = []
            for item in items[1:]:
                try:
                    text = await item.inner_text()
                    parts = text.strip().split("\n")
                    if parts and parts[0].strip().isdigit():
                        parts = parts[1:]
                    buyer = parts[0].strip() if parts else ""
                    msg = parts[1].strip() if len(parts) > 1 else ""

                    skip_kw = ["\u901a\u77e5", "\u7cfb\u7edf", "\u6d88\u606f",
                              "\u6d3b\u52a8", "\u95f2\u9c7c", "\u5b98\u65b9"]
                    if any(kw in buyer for kw in skip_kw):
                        continue
                    if not buyer or not msg:
                        continue
                    if buyer in self._replied:
                        continue
                    candidates.append((buyer, msg))
                except:
                    continue

            if not candidates:
                return []

            print(f"  [DEBUG] {len(candidates)} new: {[c[0] for c in candidates]}")

            for buyer, msg in candidates:
                try:
                    # Re-query items fresh (old refs go stale after navigation)
                    items2 = await self.page.query_selector_all("[class*=conversation]")
                    clicked = False
                    for item in items2[1:]:
                        try:
                            t = await item.inner_text()
                            if buyer in t:
                                await item.click()
                                clicked = True
                                break
                        except:
                            continue

                    if not clicked:
                        print(f"  [!] Could not click {buyer}")
                        continue

                    await asyncio.sleep(2)
                    print(f"\n[MSG] {buyer}: {msg[:50]}...")

                    # Reply in-chat
                    if self.ai.detect_payment(msg):
                        await self._send_message("??")
                    else:
                        reply = "?? ?? ?????"
                        print(f"  [BOT] -> {reply}")
                        ok = await self._send_message(reply)
                        if ok:
                            self._replied.add(buyer)

                    # Back to list
                    await self.page.goto("https://www.goofish.com/im", timeout=10000)
                    await asyncio.sleep(2)

                except Exception as e:
                    print(f"  [!] Error handling {buyer}: {e}")
                    try:
                        await self.page.goto("https://www.goofish.com/im", timeout=10000)
                        await asyncio.sleep(2)
                    except:
                        pass

        except Exception as e:
            print(f"  [!] _check_new_messages: {e}")
        return []

    async def _get_current_chat_info(self):
        """Get current chat buyer info and last message"""
        try:
            name_el = await self.page.query_selector(".chat-name, .contact-name, [class*=name]")
            buyer_name = await name_el.inner_text() if name_el else "Buyer"

            msgs = await self.page.query_selector_all(".message-item, .msg-item, [class*=message]")
            if msgs:
                last = msgs[-1]
                content = await last.inner_text()
                buyer_id = buyer_name.replace(" ", "_").lower()
                return {
                    "buyer_name": buyer_name,
                    "buyer_id": buyer_id,
                    "message": content,
                    "chat_id": self.page.url,
                }
        except Exception as e:
            print(f"  [DEBUG] get_chat_info error: {e}")
        return None
    async def _handle_message(self, msg):
        """Handle a new message: AI reply or process payment"""
        buyer_name = msg["buyer_name"]
        buyer_id = msg["buyer_id"]
        message = msg["message"]
        chat_id = msg["chat_id"]

        print(f"\n[MSG] {buyer_name}: {message[:50]}...")

        # Log to database
        log_chat(buyer_id, chat_id, "buyer", message)

        # Check if payment notification
        if self.ai.detect_payment(message):
            await self._handle_payment(buyer_name, buyer_id, chat_id, message)
            return

        # Auto-reply
        reply = "?? ?? ?????"
        print(f"  [BOT] -> {reply}")
        await self._send_message(reply)
        log_chat(buyer_id, chat_id, "bot", reply)


    async def _send_message(self, text):
        """Type and send a message in current chat"""
        try:
            # Try multiple selectors for chat input
            input_sel = "textarea, input[type=text], [contenteditable=true], .input-area textarea, [class*=input], [class*=send], [class*=chat] input, [class*=chat] textarea, [role=textbox]"
            input_el = await self.page.query_selector(input_sel)
            if not input_el:
                # Try clicking the input area first
                await self.page.click("body")
                await asyncio.sleep(0.3)
                input_el = await self.page.query_selector(input_sel)
            if input_el:
                await input_el.click()
                await asyncio.sleep(0.5)
                # insertText works with any focused element and any charset
                await self.page.keyboard.insertText(text)
                await asyncio.sleep(0.5)
                await self.page.keyboard.press("Enter")
                await asyncio.sleep(1)
                return True
            else:
                print(f"  [X] Input not found")
                return False
        except Exception as e:
            print(f"  [X] Send failed: {e}")
        return False

    async def _handle_payment(self, buyer_name, buyer_id, chat_id, message):
        """Handle payment confirmation and deliver"""
        print(f"  [$] Payment detected from {buyer_name}!")

        # Create order in database
        order_id = create_order(
            buyer_name=buyer_name,
            buyer_id=buyer_id,
            chat_id=chat_id,
            country=self.country
        )
        update_order(order_id, status="paid", paid_at=datetime.now().isoformat())

        # Reply immediately
        reply = f"鏀跺埌"
        await self._send_message(reply)
        log_chat(buyer_id, chat_id, "bot", reply)

        # Trigger account creation
        await self._deliver_account(order_id, buyer_id, chat_id)

    async def _deliver_account(self, order_id, buyer_id, chat_id):
        """Run registration script and deliver account"""
        print(f"  [>] Delivering order #{order_id}...")

        try:
            # Run the registration script
            script_dir = Path(__file__).parent
            result = await asyncio.create_subprocess_exec(
                sys.executable, "main.py", "-c", "config.json",
                cwd=str(script_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(
                result.communicate(), timeout=300
            )
            output = stdout.decode("utf-8", errors="replace")

            # Parse result
            email = ""
            phone = ""
            for line in output.split("\n"):
                if "Email:" in line:
                    email = line.split("Email:")[-1].strip()
                if "Phone:" in line:
                    phone = line.split("Phone:")[-1].strip()

            if email:
                # Update order
                update_order(
                    order_id,
                    status="delivered",
                    email=email,
                    phone=phone,
                    delivered_at=datetime.now().isoformat()
                )

                # Send account info to buyer
                msg = f"Your Grindr account is ready!\\nEmail: {email}\\nPassword: (check your registration)\\n\\nEnjoy! Any questions feel free to ask."
                await self._send_message(msg)
                log_chat(buyer_id, chat_id, "bot", msg)
                print(f"  [OK] Order #{order_id} delivered!")

            else:
                print(f"  [X] Order #{order_id} email not parsed")

        except asyncio.TimeoutError:
            print(f"  [X] Order #{order_id} registration timeout")
        except Exception as e:
            print(f"  [X] Delivery error: {e}")

    async def _process_paid_orders(self):
        """Process any pending paid orders"""
        from xianyu_orders import get_pending_orders
        orders = get_pending_orders()
        for order in orders:
            if order["status"] == "paid" and not order.get("email"):
                print(f"  [>] Processing pending order #{order['id']}")
                await self._deliver_account(
                    order["id"],
                    order["buyer_id"],
                    order["chat_id"]
                )


async def main():
    config_path = Path(__file__).parent / "config.json"
    with open(config_path, "r", encoding="utf-8-sig") as f:
        config = json.load(f)

    init_db()
    bot = XianyuBot(config)
    await bot.start_browser()
    await bot.login_check()
    await bot.monitor_messages()


if __name__ == "__main__":
    asyncio.run(main())