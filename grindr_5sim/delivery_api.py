# -*- coding: utf-8 -*-
"""5sim delivery bridge - no dependencies
POST /buy  -> buy phone + background SMS polling
GET  /code/<id> -> check code
GET  /store -> list active
GET  /health -> status + balance
"""

import sys, os, json, time, threading, logging
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from socketserver import ThreadingMixIn

sys.path.insert(0, str(Path(__file__).parent))
from fivesim_client import FiveSimClient

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger("delivery")

CONFIG_PATH = Path(__file__).parent / "config.json"
config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
sim_cfg = config["5sim"]
ret_cfg = config.get("retry", {})
xianyu_cfg = config.get("xianyu", {})

XIANYU_API_BASE = xianyu_cfg.get("api_base", "http://localhost:9000")
XIANYU_API_KEY = xianyu_cfg.get("api_key", "")

_store = {}
_lock = threading.Lock()


class Record:
    def __init__(self, aid, phone, product, country, operator, price, **kw):
        self.id = aid; self.phone = phone; self.product = product
        self.country = country; self.operator = operator; self.price = price
        self.code = None; self.status = "PENDING"; self.created_at = time.time()
        self.cookie_id = kw.get("cookie_id", "")
        self.buyer_id = kw.get("buyer_id", "")
        self.chat_id = kw.get("chat_id", "")
        self.order_id = kw.get("order_id", "")


def make_client():
    cli = FiveSimClient(sim_cfg["api_key"], base_url=sim_cfg.get("base_url", "https://5sim.net/v1"))
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    cli.session.verify = False
    _orig_get = cli.session.get
    def _get_with_timeout(url, **kw):
        kw.setdefault("timeout", 60)
        return _orig_get(url, **kw)
    cli.session.get = _get_with_timeout
    return cli


def poll_sms(rec):
    cli = make_client()
    deadline = time.time() + ret_cfg.get("sms_timeout_seconds", 300)
    interval = ret_cfg.get("poll_interval_seconds", 5)
    logger.info(f"[BG] Polling #{rec.id} phone={rec.phone}")
    while time.time() < deadline:
        try:
            data = cli.check_activation(rec.id)
            rec.status = data.get("status", "")
            if rec.status == "RECEIVED":
                sms = data.get("sms", [])
                if sms:
                    rec.code = sms[-1].get("code", "")
                    logger.info(f"[BG] SMS #{rec.id}: {rec.code}")
                    send_callback(rec)
                    return
            elif rec.status in ("CANCELED", "BANNED", "FINISHED"):
                logger.warning(f"[BG] #{rec.id} ended: {rec.status}")
                return
        except Exception as e:
            logger.error(f"[BG] Poll error #{rec.id}: {e}")
        time.sleep(interval)
    logger.warning(f"[BG] Timeout #{rec.id}")


def send_callback(rec):
    if not XIANYU_API_KEY or not rec.cookie_id:
        return
    import urllib.request

    chat_id = rec.chat_id
    to_user_id = rec.buyer_id or ""

    # Resolve chat_id from xianyu SQLite DB
    if not chat_id and to_user_id:
        try:
            import sqlite3
            db_path = r"C:\Users\32657\Desktop\iwen-codex\codex-list\xianyu-auto-reply-fix\data\xianyu_data.db"
            db = sqlite3.connect(db_path)
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT chat_id FROM chat_messages WHERE cookie_id=? AND sender_id=? ORDER BY created_at DESC LIMIT 1",
                (rec.cookie_id, to_user_id)
            ).fetchone()
            db.close()
            if row and row["chat_id"]:
                chat_id = row["chat_id"]
                logger.info(f"[CB] Resolved chat_id={chat_id} from DB for buyer={to_user_id}")
            else:
                logger.warning(f"[CB] No chat_id found in DB for cookie={rec.cookie_id} buyer={to_user_id}")
        except Exception as e:
            logger.warning(f"[CB] DB lookup failed: {e}")

    payload = json.dumps({
        "api_key": XIANYU_API_KEY,
        "cookie_id": rec.cookie_id,
        "chat_id": chat_id or "",
        "to_user_id": to_user_id,
        "message": f"[自动发货] 验证码: {rec.code}\n手机号: {rec.phone}",
    }).encode()

    try:
        req = urllib.request.Request(f"{XIANYU_API_BASE}/send-message", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        resp = urllib.request.urlopen(req, timeout=15)
        body = resp.read().decode()
        result = json.loads(body)
        if result.get("success"):
            logger.info(f"[CB] Code sent #{rec.id} OK")
        else:
            logger.error(f"[CB] Code sent #{rec.id} FAILED: {body}")
    except Exception as e:
        logger.error(f"[CB] Fail #{rec.id}: {e}")


def do_buy(data):
    product = data.get("product", sim_cfg.get("product", "grindr"))
    country = data.get("country", sim_cfg.get("country", "england"))
    operator = data.get("operator", sim_cfg.get("operator", "any"))

    cli = make_client()
    try:
        bal = cli.get_balance()
        logger.info(f"[$] Balance: {bal} RUB")
    except Exception as e:
        return {"error": f"5sim balance: {e}"}

    try:
        act = cli.buy_activation(product=product, country=country, operator=operator)
    except Exception as e:
        return {"error": f"5sim buy: {e}"}

    logger.info(f"[OK] Bought: {act.phone} | {operator} | {act.price} RUB | #{act.id}")

    extra = {k: v for k, v in data.items() if k not in ("product", "country", "operator")}
    rec = Record(act.id, act.phone, product, country, operator, act.price, **extra)
    with _lock:
        _store[act.id] = rec

    threading.Thread(target=poll_sms, args=(rec,), daemon=True).start()

    return {
        "data": f"[自动发货] 手机号: {act.phone}\n运营商: {operator}\n验证码收到后自动发送，请稍候。",
        "phone": act.phone, "activation_id": act.id,
        "operator": operator, "price": act.price,
    }


_buy_results = {}
_buy_lock = threading.Lock()
_req_counter = 0


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length)) if length else {}

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            bal = None
            try: bal = make_client().get_balance()
            except: pass
            return self._json({"status": "ok", "balance": bal})
        if path == "/":
            return self._json({"service": "5sim-delivery-bridge",
                "endpoints": ["POST /buy", "GET /code/<id>", "GET /store", "GET /health"]})
        if path == "/store":
            with _lock:
                items = [{"id": r.id, "phone": r.phone, "status": r.status,
                    "has_code": r.code is not None, "age_s": round(time.time()-r.created_at, 1)}
                    for r in _store.values()]
            return self._json({"count": len(items), "items": items})
        if path.startswith("/code/"):
            aid = int(path.split("/")[-1])
            with _lock:
                rec = _store.get(aid)
            if not rec:
                return self._json({"error": "not found"}, 404)
            if rec.code is None:
                try:
                    data = make_client().check_activation(aid)
                    rec.status = data.get("status", "")
                    if rec.status == "RECEIVED":
                        sms = data.get("sms", [])
                        if sms: rec.code = sms[-1].get("code", "")
                except: pass
            return self._json({"code": rec.code, "status": rec.status, "phone": rec.phone})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/buy":
            return self._json({"error": "not found"}, 404)
        data = self._read_body()

        global _req_counter
        with _buy_lock:
            _req_counter += 1
            rid = _req_counter
            _buy_results[rid] = {"done": False, "result": None}

        def _run():
            result = do_buy(data)
            with _buy_lock:
                _buy_results[rid] = {"done": True, "result": result}

        threading.Thread(target=_run, daemon=True).start()

        deadline = time.time() + 90
        while time.time() < deadline:
            with _buy_lock:
                entry = _buy_results.get(rid)
            if entry and entry["done"]:
                result = entry["result"]
                with _buy_lock:
                    _buy_results.pop(rid, None)
                if "error" in result:
                    return self._json(result, 500)
                return self._json(result)
            time.sleep(0.5)

        with _buy_lock:
            _buy_results.pop(rid, None)
        return self._json({"error": "timeout (>90s)"}, 504)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("DELIVERY_API_PORT", 5005))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    logger.info(f"[*] Bridge on http://0.0.0.0:{port} | {sim_cfg.get('product','?')}/{sim_cfg.get('country','?')}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
