# -*- coding: utf-8 -*-
"""5sim -> Grindr ADB"""

import sys, json, os, time, argparse
from pathlib import Path
from fivesim_client import FiveSimClient
from grindr_register import GrindrRegistrar, RegistrationResult

COUNTRY_ALIAS = {
    "united kingdom":"england","uk":"england","britain":"england",
    "usa":"usa","united states":"usa","germany":"germany",
    "france":"france","canada":"canada","australia":"australia",
    "malaysia":"malaysia","indonesia":"indonesia",
    "india":"india","philippines":"philippines",
    "austria":"austria","england":"england",
}

def normalize(name):
    return COUNTRY_ALIAS.get(name.lower(), name.lower().replace(" ", ""))

def load_config(path="config.json"):
    p = Path(path)
    if not p.exists():
        print(f"[X] Config not found: {path}")
        sys.exit(1)
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def run(config, dry_run=False):
    sim = config["5sim"]
    grd = config["grindr"]
    ret = config["retry"]
    country = normalize(sim.get("country", "indonesia"))
    operator = sim.get("operator", "any")
    proxy_url = config.get("proxy", {}).get("grindr", None)
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    client = FiveSimClient(sim["api_key"], proxies=proxies)
    registrar = GrindrRegistrar(
        email_domain=grd.get("email_domain", "gmail.com"),
        password_length=grd.get("password_length", 12),
        age=grd.get("age", 25),
        profile_name=grd.get("profile_name", ""),
    )

    print("=" * 60)
    print(f"[*] 5sim -> Grindr | {country} / {operator}")
    print("=" * 60)

    try:
        bal = client.get_balance()
    except Exception as e:
        print(f"[X] Balance: {e}")
        return
    print(f"[$] Balance: {bal} RUB")

    if dry_run:
        if operator == "auto":
            client.get_best_operator("grindr", country)
        return

    try:
        act = client.buy_activation(product="grindr", country=country, operator=operator)
        print(f"  [OK] Phone: {act.phone} | {act.operator} | {act.price} RUB")
    except Exception as e:
        print(f"  [X] Buy failed: {e}")
        return

    sms_timeout = ret.get("sms_timeout_seconds", 120)
    poll = ret.get("poll_interval_seconds", 5)
    max_retry = ret.get("max_retries", 5)

    for attempt in range(1, max_retry + 1):
        print(f"\n  [Retry {attempt}/{max_retry}]")
        # Launch Grindr before each attempt
        os.system("adb shell am force-stop com.grindrapp.android > nul 2>&1")
        time.sleep(1)
        os.system("adb shell monkey -p com.grindrapp.android 1 > nul 2>&1")
        time.sleep(4)
        result = registrar.register(
            phone_number=act.phone,
            get_verification_code=lambda: client.wait_for_sms(act.id, sms_timeout, poll),
            max_wait=sms_timeout,
        )

        if result.success:
            client.finish_activation(act.id)
            print(f"\n[SUCCESS] Attempt {attempt}")
            print(f"  Email: {result.email}")
            print(f"  Phone: {result.phone}")
            # Save to database
            try:
                from xianyu_orders import create_order, update_order
                oid = create_order(buyer_name="manual", buyer_id="manual", chat_id="manual",
                                   country=country)
                update_order(oid, status="created", email=result.email,
                           password=result.password, phone=result.phone,
                           notes=f"Attempt {attempt}")
                print(f"  [DB] Saved as order #{oid}")
            except Exception as e:
                print(f"  [DB] Save failed: {e}")
            
            # Handle post-registration consent/setup pages
            registrar.post_register_setup()
            if config.get("grindr", {}).get("auto_logout", True):
                time.sleep(2)
                registrar.logout()
            return

        # SMS timeout: will retry with fresh launch

    # All retries failed
    try:
        client.cancel_activation(act.id)
        print(f"  [Refund] #{act.id}")
    except:
        pass
    print(f"\n[X] All {max_retry} attempts failed")

def main():
    p = argparse.ArgumentParser(description="5sim -> Grindr (ADB)")
    p.add_argument("-c", "--config", default="config.json")
    p.add_argument("-n", "--count", type=int, default=1)
    p.add_argument("-d", "--dry-run", action="store_true")
    p.add_argument("--country", type=str, default=None)
    args = p.parse_args()
    config = load_config(args.config)
    if args.country:
        config["5sim"]["country"] = args.country
    for i in range(args.count):
        if args.count > 1:
            print(f"\n{'='*60}\n  Target: #{i+1}/{args.count}\n{'='*60}")
        run(config)

if __name__ == "__main__":
    main()