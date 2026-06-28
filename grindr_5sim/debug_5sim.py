"""5sim 调试工具 - 排查收不到码的问题"""
import json, sys, time
from fivesim_client import FiveSimClient

def debug():
    with open("config.json", "r", encoding="utf-8-sig") as f:
        cfg = json.load(f)

    client = FiveSimClient(cfg["5sim"]["api_key"])

    # 1. 查余额
    print("=" * 50)
    print("1. 余额检查")
    try:
        bal = client.get_balance()
        print(f"   [✓] 余额: {bal} RUB")
    except Exception as e:
        print(f"   [✗] 查询失败: {e}")

    # 2. 查订单历史
    print("\n2. 最近订单")
    try:
        orders = client.get_orders("activations")
        data = orders.get("data", orders.get("Data", []))
        if data:
            for o in data[:5]:
                oid, phone, status = o.get("ID", "?"), o.get("phone", "?"), o.get("Status", "?")
                print(f"   ID:{oid} 电话:{phone} 状态:{status}")
        else:
            print("   暂无订单")
    except Exception as e:
        print(f"   [✗] 查询失败: {e}")

    # 3. 测试买号+等码（用便宜服务）
    print("\n3. 测试接码能力（买一个低价号码试等 SMS）")
    country = cfg["5sim"].get("country", "indonesia")
    try:
        act = client.buy_activation(product="grindr", country=country)
        print(f"   [✓] 号码: {act.phone}, ID: {act.id}, 价格: {act.price} RUB")
        print(f"   [*] 等待 SMS... (60s 超时)")

        code = client.wait_for_sms(act.id, max_wait=60, poll_interval=5)
        if code:
            print(f"   [✓] 收到验证码: {code}")
            client.finish_activation(act.id)
        else:
            print(f"   [✗] 60 秒未收到码")
            print(f"   [*] 取消订单退款...")
            client.cancel_activation(act.id)
            print(f"   [✓] 已取消")
    except Exception as e:
        print(f"   [✗] 失败: {e}")

    print("\n" + "=" * 50)
    print("建议:")
    print("  - 余额不足 → https://5sim.net 充值")
    print("  - 一直没码 → 换国家/运营商，或联系 5sim 客服")
    print("  - API Key 问题 → https://5sim.net/settings 重新生成")

if __name__ == "__main__":
    debug()
