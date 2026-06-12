import time


def ask(question: str, history: list[dict] | None = None, delay: float = 0.0) -> str:
    if isinstance(history, (int, float)):
        delay = float(history)
        history = None
    if delay:
        time.sleep(delay)

    history = history or []
    normalized = question.strip()

    if history and any(token in normalized.lower() for token in ["what did i", "earlier", "previous", "just say"]):
        previous_user_messages = [m["content"] for m in history if m.get("role") == "user"]
        if previous_user_messages:
            return f"You previously said: {previous_user_messages[-1]}"

    lowered = normalized.lower()
    if "docker" in lowered:
        return "Docker packages the agent and its dependencies so the same artifact runs locally and in production."
    if "redis" in lowered:
        return "Redis is used for shared runtime state: conversation history, rate limits, and monthly spend."
    if "health" in lowered or "ready" in lowered:
        return "Health checks confirm the process is alive; readiness checks confirm dependencies are available."

    return f"Mock answer: received '{normalized}'."


def ask_stream(question: str):
    for word in ask(question).split():
        yield word + " "
