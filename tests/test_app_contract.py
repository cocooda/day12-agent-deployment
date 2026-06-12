import asyncio
import os
import unittest

os.environ.setdefault("AGENT_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "2")
os.environ.setdefault("MONTHLY_BUDGET_USD", "0.03")
os.environ.setdefault("ESTIMATED_COST_PER_REQUEST_USD", "0.01")

from fastapi.testclient import TestClient


class FakeAsyncRedis:
    def __init__(self):
        self.values = {}
        self.zsets = {}
        self.lists = {}
        self.closed = False
        self.fail_ping = False

    async def ping(self):
        if self.fail_ping:
            raise ConnectionError("redis unavailable")
        return True

    async def close(self):
        self.closed = True

    async def zremrangebyscore(self, key, min_score, max_score):
        self.zsets[key] = {
            member: score
            for member, score in self.zsets.get(key, {}).items()
            if not (float(min_score) <= score <= float(max_score))
        }

    async def zcard(self, key):
        return len(self.zsets.get(key, {}))

    async def zadd(self, key, mapping):
        self.zsets.setdefault(key, {}).update(mapping)

    async def expire(self, key, seconds):
        return True

    async def get(self, key):
        return self.values.get(key)

    async def incrbyfloat(self, key, amount):
        new_value = float(self.values.get(key, "0")) + float(amount)
        self.values[key] = str(new_value)
        return new_value

    async def lrange(self, key, start, end):
        items = self.lists.get(key, [])
        if end == -1:
            end = len(items) - 1
        return items[start : end + 1]

    async def rpush(self, key, *values):
        self.lists.setdefault(key, []).extend(values)
        return len(self.lists[key])

    async def ltrim(self, key, start, end):
        items = self.lists.get(key, [])
        if end == -1:
            end = len(items) - 1
        self.lists[key] = items[start : end + 1]


class AppContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import main

        cls.main = main

    def setUp(self):
        self.redis = FakeAsyncRedis()
        self.main.app.state.redis = self.redis
        self.client = TestClient(self.main.app)

    def test_health_and_ready(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/ready").status_code, 200)

        self.redis.fail_ping = True
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "not_ready")

    def test_auth_required_and_ask_uses_history(self):
        response = self.client.post(
            "/ask", json={"user_id": "alice", "question": "My name is Alice"}
        )
        self.assertEqual(response.status_code, 401)

        headers = {"X-API-Key": "test-key"}
        first = self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "alice", "question": "My name is Alice"},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["metadata"]["history_messages_used"], 0)

        second = self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "alice", "question": "What did I just say?"},
        )
        self.assertEqual(second.status_code, 200)
        self.assertGreaterEqual(second.json()["metadata"]["history_messages_used"], 2)
        self.assertIn("My name is Alice", second.json()["answer"])

    def test_rate_limit_and_budget_guard(self):
        headers = {"X-API-Key": "test-key"}
        for i in range(2):
            response = self.client.post(
                "/ask",
                headers=headers,
                json={"user_id": "rate-user", "question": f"hello {i}"},
            )
            self.assertEqual(response.status_code, 200)

        limited = self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "rate-user", "question": "too much"},
        )
        self.assertEqual(limited.status_code, 429)

        self.main.settings.rate_limit_per_minute = 10
        self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "budget-user", "question": "one"},
        )
        self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "budget-user", "question": "two"},
        )
        self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "budget-user", "question": "three"},
        )
        budget = self.client.post(
            "/ask",
            headers=headers,
            json={"user_id": "budget-user", "question": "four"},
        )
        self.assertEqual(budget.status_code, 402)


if __name__ == "__main__":
    unittest.main()
