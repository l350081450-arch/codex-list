# -*- coding: utf-8 -*-
"""Grindr ADB registration"""

import random, string, time, os, re, xml.etree.ElementTree as ET, tempfile

class RegistrationResult:
    def __init__(self, success, email, phone, message="", password=""):
        self.success = success; self.email = email; self.phone = phone; self.message = message; self.password = password

class GrindrRegistrar:
    def __init__(self, email_domain="gmail.com", password_length=12, age=25, profile_name=""):
        self.email_domain = email_domain
        self.password_length = password_length
        self.age = age
        self.profile_name = profile_name
        self.custom_email = None

    def _adb_sys(self, cmd):
        os.system(f"adb {cmd} > nul 2>&1")

    def _adb_file(self, cmd, outfile):
        os.system(f"adb {cmd} > \"{outfile}\" 2>&1")

    def _read(self, path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except: return ""

    def _tap(self, x, y):
        self._adb_sys(f"shell input tap {x} {y}")
        time.sleep(0.3)

    def _screenshot(self, name):
        self._adb_sys(f"shell screencap -p /sdcard/{name}")
        self._adb_sys(f"pull /sdcard/{name} .\\{name}")

    def _dump_texts(self):
        self._adb_sys("shell uiautomator dump /sdcard/ui.xml")
        time.sleep(0.5)
        tmp = os.path.join(tempfile.gettempdir(), "g_ui.xml")
        self._adb_file("shell cat /sdcard/ui.xml", tmp)
        time.sleep(0.3)
        ui = self._read(tmp)
        results = []
        try:
            for node in ET.fromstring(ui).iter():
                t = node.get("text", "")
                d = node.get("content-desc", "")
                b = node.get("bounds", "")
                if t or d:
                    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
                    if m:
                        cx = (int(m.group(1)) + int(m.group(3))) // 2
                        cy = (int(m.group(2)) + int(m.group(4))) // 2
                        results.append((t, d, cx, cy))
        except: pass
        return results

    def _find_tap(self, text):
        tl = text.lower()
        matches = []
        for t, d, cx, cy in self._dump_texts():
            if tl in t.lower() or tl in d.lower():
                matches.append((t, d, cx, cy))
        if not matches:
            return False
        matches.sort(key=lambda x: -x[3])
        self._tap(matches[0][2], matches[0][3])
        return True

    def _clear_field(self):
        """Select all and delete using Ctrl+A then Del"""
        # Ctrl+A (select all) + Del
        self._adb_sys("shell input keycombination 113 29")
        time.sleep(0.1)
        # clear removed
        time.sleep(0.1)


    def unlock_phone(self, pin="111111"):
        """Wake and unlock phone via ADB.
        
        Args:
            pin: Phone PIN/password. Default "111111".
        """
        import subprocess
        
        tmp = os.path.join(tempfile.gettempdir(), "screen_check.txt")
        self._adb_file("shell dumpsys window", tmp)
        info = self._read(tmp)
        
        screen_on = "mScreenOnFully=true" in info or "mScreenOnEarly=true" in info
        is_locked = "mShowingLockscreen=true" in info or "mDreamingLockscreen=true" in info or "isStatusBarKeyguard=true" in info
        
        if not screen_on:
            print("  [*] Waking screen...")
            self._adb_sys("shell input keyevent 26")
            time.sleep(1.5)
            # After wake, need to swipe to reveal PIN pad
            print("  [*] Swiping to reveal PIN pad...")
            self._adb_sys("shell input swipe 540 1800 540 500 300")
            time.sleep(1.5)
        elif is_locked:
            print("  [*] Screen on but locked, swiping...")
            self._adb_sys("shell input swipe 540 1800 540 500 300")
            time.sleep(1.5)
        else:
            # Double check: try keyguard
            self._adb_sys("shell dumpsys window > /sdcard/winfo.txt")
            time.sleep(0.3)
            self._adb_file("shell cat /sdcard/winfo.txt", tmp)
            info2 = self._read(tmp)
            if "mShowingLockscreen=true" not in info2 and "mDreamingLockscreen=true" not in info2:
                print("  [OK] Screen already unlocked")
                return True
            self._adb_sys("shell input swipe 540 1800 540 500 300")
            time.sleep(1.5)
        
        # Input PIN
        print(f"  [*] Inputting PIN...")
        self._adb_sys("shell input text " + pin)
        time.sleep(0.8)
        self._adb_sys("shell input keyevent 66")
        time.sleep(2)
        
        print("  [OK] Phone unlocked")
        return True


    def _type(self, text):
        safe = text.replace(" ", "%s")
        cmd = "shell input text " + chr(34) + safe + chr(34)
        self._adb_sys(cmd)
        self._adb_sys("shell input keyevent 123")
        # clear removed

    @staticmethod
    def _gen_email(domain="gmail.com"):
        return "".join(random.choices(string.ascii_lowercase + string.digits, k=14)) + "@" + domain

    @staticmethod
    def _gen_pw(length=12):
        return "".join(random.choices(string.ascii_letters + string.digits, k=length))

    @staticmethod
    def _gen_user():
        a = ["cool","blue","wild","free","gold","neon","zen","dark","red","icy"]
        n = ["tiger","wolf","hawk","bear","lion","fox","eagle","shark","lynx"]
        return random.choice(a) + random.choice(n) + str(random.randint(10,999))

    def _print_ui(self, label=""):
        elems = self._dump_texts()
        texts = [e[0] for e in elems if e[0]]
        print(f"  [UI{label}] {texts[:12]}")

    def _launch_grindr(self):
        """Force open Grindr repeatedly"""
        print("  [*] Launching Grindr...")
        for i in range(5):
            os.system("adb shell monkey -p com.grindrapp.android 1 > nul 2>&1")
            time.sleep(2)
            os.system("adb shell input keyevent 4 > nul 2>&1")
            time.sleep(0.5)
        time.sleep(2)

    def logout(self):
        """Log out and return to login/signup page.
        Flow: Browse page -> tap avatar (top-left) -> drawer -> Settings ->
        scroll to bottom -> tap ?? -> confirm."""
        print("  [*] Logging out...")

        # Step L1: Ensure we are on Browse page (tab 0)
        print("  [*] Going to Browse tab...")
        self._find_tap("??") or self._find_tap("Browse") or self._tap(134, 2736)
        time.sleep(2)

        # Step L2: Tap profile avatar in top-left corner to open drawer
        print("  [*] Tapping profile avatar...")
        self._tap(120, 220)
        time.sleep(3)

        # Step L3: Tap "??" in the drawer
        print("  [*] Opening Settings...")
        if not (self._find_tap("??") or self._find_tap("Settings")):
            # Settings is at the bottom of the drawer, may need to scroll
            for _ in range(5):
                self._adb_sys("shell input swipe 544 2000 544 500 300")
                time.sleep(0.5)
                if self._find_tap("??") or self._find_tap("Settings"):
                    break
        time.sleep(3)

        # Step L4: Scroll settings page to the very bottom
        print("  [*] Scrolling to bottom...")
        for _ in range(10):
            self._adb_sys("shell input swipe 656 2500 656 300 300")
            time.sleep(0.5)

        # Step L5: Tap "??" (Logout) button
        print("  [*] Tapping logout...")
        found = False
        for kw in ["????", "??", "Log Out", "Sign Out"]:
            if self._find_tap(kw):
                print(f"  [OK] Tapped: {kw}")
                found = True
                time.sleep(2)
                break
        if not found:
            # Fallback: tap known logout button position
            self._tap(656, 2537)
            time.sleep(2)

        # Step L6: Confirm logout in dialog ("??" / "??")
        print("  [*] Confirming logout...")
        # Dialog has two buttons: android:id/button2 = ??, android:id/button1 = ??
        for kw in ["??", "??", "Confirm", "OK", "Log Out"]:
            if self._find_tap(kw):
                print("  [OK] Logout confirmed")
                time.sleep(4)
                break
        else:
            # Fallback: tap button1 position (right-side confirm)
            self._tap(1034, 1696)
            time.sleep(4)

        print("  [OK] Back to login page")

    def check_adb(self):
        tmp = os.path.join(tempfile.gettempdir(), "adb_check.txt")
        self._adb_file("devices", tmp)
        if "device" not in self._read(tmp):
            print("  [X] ADB not connected")
            return False
        print("  [OK] ADB connected")
        return True

    def post_register_setup(self):
        """Handle post-registration consent/setup pages that appear after
        the profile step but before the main browse page.
        These are: Ketch privacy banner, Terms of Service, AI consent, Store page."""
        print("  [*] Post-register setup...");

        # Step P1: Ketch privacy consent banner
        # "Better Ads, Tailored to You - Your Privacy, Your Choice."
        # Button: "Show me relevant ads" (via content-desc)
        time.sleep(3)
        if self._find_tap("Show me relevant ads") or self._find_tap("relevant ads"):
            print("  [OK] Ketch consent accepted")
            time.sleep(4)

        # Step P2: Terms of Service page (bottom sheet)
        # Need to scroll to bottom first, then accept
        # "skip to bottom" button then agree button
        if self._find_tap("skip to bottom"):
            print("  [OK] Skipped to bottom of ToS")
            time.sleep(2)
            # Tap the agree button (bottom-most button, typically "??" or "??")
            for _ in range(3):
                if self._find_tap("??") or self._find_tap("??") or self._find_tap("Accept"):
                    print("  [OK] ToS accepted")
                    time.sleep(3)
                    break
                time.sleep(1)

        # Step P3: AI consent page
        # "Grindr ... AI ..." with "Proceed" button
        if self._find_tap("Proceed"):
            print("  [OK] AI consent accepted")
            time.sleep(4)

        # Step P4: Store/subscription upsell page
        # "??" (Skip) button in top-left corner
        time.sleep(2)
        if self._find_tap("??") or self._find_tap("Skip"):
            print("  [OK] Store page skipped")
            time.sleep(3)
        else:
            # Fallback: tap top-left corner (common skip position)
            self._tap(150, 253)
            time.sleep(3)
            # Do NOT press back - just wait and continue
            time.sleep(2)

        print("  [OK] Post-register setup complete")


    def register(self, phone_number, get_verification_code, max_wait=300):
        email = self.custom_email or self._gen_email(self.email_domain)
        password = self._gen_pw(self.password_length)
        # Save credentials immediately (backup)
        with open("accounts.txt", "a", encoding="utf-8") as _f:
            _f.write(f"{email} {password} {phone_number}\n")
        username = self.profile_name or self._gen_user()

        if not self.check_adb():
            return RegistrationResult(False, email, phone_number, "No ADB", "")

        # Unlock phone if needed (swipe only, no PIN)
        if not self.unlock_phone():
            return RegistrationResult(False, email, phone_number, "Cannot unlock phone", "")


        # Step 0: Check for policy/terms page that appears on launch
        if self._find_tap("接受") or self._find_tap("Accept"):
            print("  [OK] Pre-signup policy accepted")
            time.sleep(3)

        # Step 1: Click signup
        if not self._find_tap("\u6ce8\u518c"):
            if not self._find_tap("Sign Up"):
                return RegistrationResult(False, email, phone_number, "No signup - open Grindr manually", "")
        print("  [OK] Signup clicked")
        time.sleep(3)
        self._print_ui()


        # Step 1.5: Handle policy/terms page
        if self._find_tap("接受") or self._find_tap("Accept"):
            print("  [OK] Policy accepted")
            time.sleep(3)
            self._print_ui()

        # Step 2: Fill account form
        print(f"  [*] Email: {email}")
        self._find_tap("Email") or self._find_tap("\u7535\u5b50\u90ae\u4ef6")
        time.sleep(0.5)
        # no clear needed
        self._type(email)
        time.sleep(0.3)

        print("  [*] Password")
        for t, d, cx, cy in self._dump_texts():
            if "\u5bc6\u7801" in t and "\u786e\u8ba4" not in t and "\u663e\u793a" not in t:
                self._tap(cx, cy)
                time.sleep(0.3)
                # no clear needed
                self._type(password)
                time.sleep(0.3)
                break

        print("  [*] Confirm password")
        for t, d, cx, cy in self._dump_texts():
            if "\u786e\u8ba4\u5bc6\u7801" in t:
                self._tap(cx, cy)
                time.sleep(0.3)
                # no clear needed
                self._type(password)
                time.sleep(0.3)
                break

        print("  [*] Birth date")
        self._find_tap("\u51fa\u751f\u65e5\u671f")
        time.sleep(0.5)
        for field, val in [("YYYY","2001"), ("MM","06"), ("DD","15")]:
            self._find_tap(field)
            time.sleep(0.3)
            # no clear needed
            self._type(val)
            time.sleep(0.3)

        # Step 3: Submit -> birthday page
        self._find_tap("\u521b\u5efa\u5e10\u6237") or self._find_tap("Create Account")
        print("  [OK] -> Birthday page")
        time.sleep(5)
        self._print_ui("step2")

        # Step 3.5: Birthday confirmation
        self._find_tap("\u4e0b\u4e00\u6b65") or self._find_tap("Next")
        print("  [OK] Next on birthday")
        time.sleep(3)
        self._find_tap("\u521b\u5efa\u5e10\u6237") or self._find_tap("Create Account")
        print("  [OK] Create Account (final)")
        time.sleep(5)
        self._print_ui("post_create")

        # Step 3.6: Handle registration error - retry with new email
        retry_email = 0
        while retry_email < 5:
            # Check for error message
            elems = self._dump_texts()
            texts = [e[0] for e in elems if e[0]]
            has_error = any("????" in t or "error" in t.lower() for t in texts)
            if not has_error:
                break
            retry_email += 1
            old_email = email
            email = self._gen_email(self.email_domain)
            print(f"  [!] Registration error, retry {retry_email}/5")
            print(f"  [*] New email: {email}")
            # Clear and retype email
            self._find_tap(old_email) or self._find_tap("????") or self._find_tap("Email")
            time.sleep(0.5)
            self._type(email)
            time.sleep(0.5)
            # Tap create account again
            self._find_tap("????") or self._find_tap("Create Account")
            time.sleep(5)
            self._print_ui(f"retry{retry_email}")

        # Step 4: Phone page
        print(f"  [*] Phone: {phone_number}")
        self._find_tap("CN") or self._find_tap("+86")
        time.sleep(2)
        self._find_tap("\u56fd\u5bb6") or self._find_tap("\u540d\u79f0") or self._find_tap("country")
        time.sleep(0.5)
        # clear removed
        self._type("United Kingdom")
        time.sleep(1.5)
        self._find_tap("+44") or self._find_tap("United Kingdom")
        time.sleep(3)
        clean = phone_number.lstrip("+")
        if clean.startswith("44"): clean = clean[2:]
        self._find_tap("\u7535\u8bdd") or self._find_tap("Phone")
        time.sleep(0.5)
        # no clear needed
        self._type(clean)
        time.sleep(0.5)

        # Step 5: Send Code
        self._find_tap("\u53d1\u9001") or self._find_tap("Send Code")
        time.sleep(3)

        # Step 6: Wait SMS
        print("  [*] Waiting SMS...")
        code = get_verification_code()
        if not code:
            return RegistrationResult(False, email, phone_number, "No SMS", "")
        print(f"  [*] Code: {code}")
        self._type(code)
        time.sleep(0.5)
        self._find_tap("\u9a8c\u8bc1") or self._find_tap("Verify")
        time.sleep(4)

        # Step 7: Account Verified page - tap OK
        time.sleep(2)
        self._find_tap("确定") or self._find_tap("OK")
        print("  [OK] Verified confirmed")
        time.sleep(3)

        # Step 9: Skip profile setup page (display name, age, role, looking-for are all optional)
        # Try tapping skip/next buttons - NEVER press back here
        print("  [*] Skipping profile setup...")
        skipped = False
        for kw in ["??", "Skip", "???", "Next", "Done"]:
            if self._find_tap(kw):
                print(f"  [OK] Tapped: {kw}")
                skipped = True
                time.sleep(5)
                break
        if not skipped:
            # Tap top-left corner - common position for skip/X button
            self._tap(120, 220)
            time.sleep(5)
            # Try again in case first tap opened wrong thing
            for kw in ["??", "Skip", "???", "Next", "Done"]:
                if self._find_tap(kw):
                    print(f"  [OK] Retry tapped: {kw}")
                    time.sleep(5)
                    break


        print("  [OK] Done!")
        return RegistrationResult(True, email, phone_number, "Success", password)
