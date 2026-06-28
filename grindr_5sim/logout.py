# -*- coding: utf-8 -*-
"""Standalone Grindr logout via ADB
Verified flow: profile-skip -> Ketch -> ToS -> AI -> Store -> Browse -> avatar -> Settings -> logout"""
import os, sys, time, re, xml.etree.ElementTree as ET, tempfile, subprocess

DUMP_TIMEOUT = 8  # seconds max for uiautomator dump

class GrindrLogout:
    def __init__(self):
        pass

    def _adb(self, cmd, timeout=10):
        """Run adb command with timeout."""
        try:
            subprocess.run(f"adb {cmd}", shell=True, timeout=timeout,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except:
            pass

    def _tap(self, x, y):
        self._adb(f"shell input tap {x} {y}")
        time.sleep(0.3)

    def _swipe(self, x1, y1, x2, y2, duration=300):
        self._adb(f"shell input swipe {x1} {y1} {x2} {y2} {duration}")
        time.sleep(0.5)

    def _dump_texts(self):
        """Dump UI texts with timeout protection."""
        try:
            subprocess.run("adb shell uiautomator dump /sdcard/ui.xml",
                          shell=True, timeout=DUMP_TIMEOUT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except:
            return []
        time.sleep(0.3)
        tmp = os.path.join(tempfile.gettempdir(), "g_ui.xml")
        try:
            subprocess.run(f'adb shell cat /sdcard/ui.xml > "{tmp}"',
                          shell=True, timeout=DUMP_TIMEOUT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except:
            return []
        try:
            with open(tmp, "r", encoding="utf-8", errors="replace") as f:
                ui = f.read()
        except:
            return []
        results = []
        try:
            for node in ET.fromstring(ui).iter():
                t = node.get("text", "")
                d = node.get("content-desc", "")
                b = node.get("bounds", "")
                rid = node.get("resource-id", "")
                clickable = node.get("clickable", "")
                if t or d:
                    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
                    if m:
                        cx = (int(m.group(1)) + int(m.group(3))) // 2
                        cy = (int(m.group(2)) + int(m.group(4))) // 2
                        results.append((t, d, cx, cy, rid, clickable))
        except:
            pass
        return results

    def _find_tap(self, text):
        tl = text.lower()
        matches = []
        for t, d, cx, cy, rid, clickable in self._dump_texts():
            if tl in t.lower() or tl in d.lower():
                matches.append((t, d, cx, cy))
        if not matches:
            return False
        matches.sort(key=lambda x: -x[3])
        self._tap(matches[0][2], matches[0][3])
        return True

    def _find_tap_by_rid(self, rid_suffix):
        """Find and tap element by resource-id suffix."""
        for t, d, cx, cy, rid, clickable in self._dump_texts():
            if rid_suffix in rid and clickable == "true":
                self._tap(cx, cy)
                return True
        return False

    def _print_ui(self):
        elems = self._dump_texts()
        texts = [(t, d) for t, d, _, _, _, _ in elems if t or d]
        print(f"  [UI] {texts}")

    # ==================== Page Handlers ====================

    def _is_page(self, *keywords):
        """Check if current page contains any of the given keywords."""
        elems = self._dump_texts()
        all_text = " ".join((t + " " + d).lower() for t, d, _, _, _, _ in elems)
        return any(kw.lower() in all_text for kw in keywords)

    def _handle_profile_page(self):
        if not self._is_page("显示名称", "添加照片", "你的个人资料"):
            return
        print("  [*] Skipping profile setup...")
        for kw in ["下一步", "Skip", "Next", "Done"]:
            if self._find_tap(kw):
                print(f"  [OK] Tapped: {kw}")
                time.sleep(5)
                return
        self._tap(120, 220)
        time.sleep(3)

    def _handle_ketch_banner(self):
        if not self._is_page("relevant ads", "only necessary", "consent preferences"):
            return
        print("  [*] Ketch consent banner - accepting...")
        self._swipe(656, 2200, 656, 900)
        time.sleep(2)
        for t, d, cx, cy, _, _ in self._dump_texts():
            if "relevant ads" in d.lower():
                self._tap(cx, cy)
                print(f"  [OK] Accepted at ({cx},{cy})")
                time.sleep(4)
                return
        self._tap(670, 1969)
        print("  [OK] Accepted (fallback)")
        time.sleep(4)

    def _handle_tos_page(self):
        if not self._is_page("skip to bottom"):
            return
        print("  [*] Terms of Service - accepting...")
        self._find_tap("skip to bottom")
        time.sleep(2)
        for kw in ["同意", "接受", "Accept", "Agree"]:
            if self._find_tap(kw):
                print(f"  [OK] Accepted: {kw}")
                time.sleep(3)
                return
        self._tap(656, 2643)
        print("  [OK] Accepted (fallback)")
        time.sleep(3)

    def _handle_ai_consent(self):
        if not self._is_page("Proceed", "AI"):
            return
        print("  [*] AI consent - accepting...")
        self._find_tap("Proceed") or self._tap(656, 2652)
        print("  [OK] Proceed")
        time.sleep(4)

    def _handle_store_page(self):
        if not self._is_page("UNLIMITED", "XTRA"):
            return
        print("  [*] Store page - skipping...")
        if self._find_tap("跳过") or self._find_tap("Skip"):
            print("  [OK] Skip button")
        else:
            self._tap(112, 253)
            print("  [OK] Top-left skip")
        time.sleep(3)

    # ==================== Main Flow ====================

    def run(self):
        print("=" * 50)
        print("[*] Grindr Logout")
        print("=" * 50)

        r = os.popen("adb devices 2>&1").read()
        if "device" not in r:
            print("[X] No ADB device")
            return

        # Phase 0: Post-registration pages
        self._handle_profile_page()
        self._handle_ketch_banner()
        self._handle_tos_page()
        self._handle_ai_consent()
        self._handle_store_page()
        print("  [OK] Post-register pages cleared")

        # Phase 1: Browse tab
        print("  [*] Going to Browse...")
        self._find_tap("浏览") or self._find_tap("Browse") or self._tap(120, 2736)
        time.sleep(2)

        # Phase 2: Open drawer via avatar
        print("  [*] Opening drawer...")
        self._tap(120, 220)
        time.sleep(3)

        # Phase 3: Settings (use resource-id)
        print("  [*] Opening Settings...")
        if not self._find_tap_by_rid("settings_layout"):
            for _ in range(5):
                self._swipe(544, 2000, 544, 500)
                if self._find_tap_by_rid("settings_layout"):
                    break
        time.sleep(3)

        # Phase 4: Scroll settings to bottom
        print("  [*] Scrolling to bottom...")
        for _ in range(10):
            self._swipe(656, 2500, 656, 300)

        # Phase 5: Find and tap logout
        print("  [*] Tapping logout...")
        for t, d, cx, cy, rid, clickable in self._dump_texts():
            tl = (t + d).lower()
            if any(kw in tl for kw in ["退出", "log out", "sign out"]) and clickable == "true":
                self._tap(cx, cy)
                print(f"  [OK] Tapped logout at ({cx},{cy})")
                time.sleep(2)
                break
        else:
            self._tap(656, 2537)
            time.sleep(2)

        # Phase 6: Confirm dialog (button1 = confirm)
        print("  [*] Confirming logout...")
        time.sleep(1)
        if not self._find_tap_by_rid("button1"):
            self._tap(1034, 1696)
        time.sleep(4)

        # Check result
        if self._is_page("Grindr", "登录", "注册"):
            print("  [OK] Logout successful!")
        else:
            print("  [?] Check screen")


if __name__ == "__main__":
    g = GrindrLogout()
    g.run()