"""
5sim.net API 客户端
支持：查询余额、购买号码、获取验证码、取消/完成订单
文档参考：https://5sim.net/docs/api
"""

import time
import requests
from typing import Optional
from dataclasses import dataclass
from enum import Enum


class ActivationStatus(Enum):
    PENDING = "PENDING"
    RECEIVED = "RECEIVED"
    FINISHED = "FINISHED"
    CANCELLED = "CANCELLED"
    BANNED = "BANNED"


@dataclass
class Activation:
    """激活订单信息"""
    id: int
    phone: str
    operator: str
    product: str
    price: float
    status: str
    sms: list = None
    country: str = ""
    created_at: str = ""

    def __post_init__(self):
        if self.sms is None:
            self.sms = []


class FiveSimClient:
    """5sim.net API 客户端"""

    def __init__(self, api_key: str, base_url: str = "https://5sim.net/v1", proxies: dict = None):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        if proxies:
            self.session.proxies.update(proxies)

        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        })

    # ── 工具方法 ──────────────────────────────────────────

    def _get(self, path: str, params: dict = None) -> dict:
        url = f"{self.base_url}/{path.lstrip('/')}"
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()



    def get_profile(self) -> dict:
        return self._get("user/profile")

    def get_balance(self) -> float:
        data = self.get_profile()
        return float(data.get("balance", 0))

    def get_best_operator(self, product: str, country: str) -> dict:
        data = self._get(f"guest/products/{product}/prices", {"country": country})
        operators = data.get("operators", {})
        if not operators:
            raise Exception("No operators available")
        for name, info in sorted(operators.items(), key=lambda x: float(x[1].get("price", 999))):
            if info.get("count", 0) > 0:
                return {"operator": name, "price": float(info.get("price", 0)), "count": info.get("count", 0)}
        raise Exception("No operators with stock")

    def buy_activation(self, product: str = "grindr", country: str = "england", operator: str = "any") -> "Activation":
        data = self._get(f"user/buy/activation/{country}/{operator}/{product}")
        return Activation(
            id=data["id"],
            phone=data["phone"],
            operator=data.get("operator", operator),
            product=product,
            price=float(data.get("price", 0)),
            status=data.get("status", "PENDING"),
            country=country,
        )

    def check_activation(self, activation_id: int) -> dict:
        return self._get(f"user/check/{activation_id}")

    def wait_for_sms(self, activation_id: int, timeout: int = 300, poll: int = 5) -> str | None:
        import time as t
        deadline = t.time() + timeout
        while t.time() < deadline:
            try:
                act = self.check_activation(activation_id)
            except Exception as e:
                print(f"  [!] Check failed: {e}")
                t.sleep(poll)
                continue
            status = act.get("status", "")
            if status == "RECEIVED":
                sms_list = act.get("sms", [])
                if sms_list:
                    return sms_list[-1].get("code", "")
            elif status in ("CANCELED", "BANNED", "FINISHED"):
                return None
            t.sleep(poll)
        return None

    def cancel_activation(self, activation_id: int) -> dict:
        return self._get(f"user/cancel/{activation_id}")

    def finish_activation(self, activation_id: int) -> dict:
        return self._get(f"user/finish/{activation_id}")

