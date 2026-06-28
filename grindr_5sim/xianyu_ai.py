# -*- coding: utf-8 -*-
import json, os, requests

SYSTEM_PROMPT = "You are a friendly Xianyu seller. Reply in Chinese, casual tone, 1-2 sentences. Product: Grindr account 15 RMB. Delivery: within 5 minutes after payment."

class AIChat:
    def __init__(self, api_key=None, api_url=None):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.api_url = api_url or "https://api.openai.com/v1/chat/completions"
        self.model = "gpt-4o-mini"

    def reply(self, buyer_name, message, history=None):
        if not self.api_key:
            return None
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        if history:
            for h in history[-6:]:
                role = "assistant" if h["role"] == "bot" else "user"
                messages.append({"role": role, "content": h["content"]})
        messages.append({"role": "user", "content": f"Buyer {buyer_name}: {message}"})
        try:
            resp = requests.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "messages": messages, "max_tokens": 150, "temperature": 0.7},
                timeout=15
            )
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            print(f"  [AI] Error: {e}")
            return None

    def detect_payment(self, message):
        keywords = ["paid", "payment", "done", "finished", "complete", "ok", "yes",
                    "bought", "purchased", "order", "ready", "go", "now", "send"]
        return any(kw in message.lower() for kw in keywords)
