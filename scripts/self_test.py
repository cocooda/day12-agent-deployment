import argparse
import sys
import time

import httpx


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test the Day 12 production agent.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--api-key", default="dev-secret-key")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    headers = {"X-API-Key": args.api_key, "Content-Type": "application/json"}
    user = f"self-test-{int(time.time())}"

    with httpx.Client(timeout=10) as client:
        health = client.get(f"{base_url}/health")
        check(health.status_code == 200 and health.json() == {"status": "ok"}, "health failed")

        ready = client.get(f"{base_url}/ready")
        check(ready.status_code == 200, f"ready failed: {ready.text}")

        unauth = client.post(f"{base_url}/ask", json={"user_id": user, "question": "hello"})
        check(unauth.status_code == 401, "auth should be required")

        first = client.post(
            f"{base_url}/ask",
            headers=headers,
            json={"user_id": user, "question": "My name is Alice"},
        )
        check(first.status_code == 200, f"ask failed: {first.text}")

        second = client.post(
            f"{base_url}/ask",
            headers=headers,
            json={"user_id": user, "question": "What did I just say?"},
        )
        check(second.status_code == 200, f"history ask failed: {second.text}")
        check("Alice" in second.json()["answer"], "history was not used")

        limited = None
        for i in range(15):
            limited = client.post(
                f"{base_url}/ask",
                headers=headers,
                json={"user_id": f"{user}-limit", "question": f"rate {i}"},
            )
            if limited.status_code == 429:
                break
        check(limited is not None and limited.status_code == 429, "rate limit did not return 429")

    print("self-test passed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"self-test failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
