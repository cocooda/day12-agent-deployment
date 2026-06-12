from datetime import datetime, timezone

from fastapi import HTTPException, status


def current_month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def check_and_record_budget(
    redis_client,
    user_id: str,
    estimated_cost_usd: float,
    monthly_budget_usd: float,
) -> dict:
    month = current_month_key()
    key = f"budget:{user_id}:{month}"
    current_raw = await redis_client.get(key)
    current = float(current_raw or 0)

    if current + estimated_cost_usd > monthly_budget_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "error": "monthly_budget_exceeded",
                "current_spend_usd": round(current, 4),
                "estimated_cost_usd": estimated_cost_usd,
                "monthly_budget_usd": monthly_budget_usd,
                "month": month,
            },
        )

    new_total = await redis_client.incrbyfloat(key, estimated_cost_usd)
    await redis_client.expire(key, 32 * 24 * 60 * 60)
    return {
        "month": month,
        "estimated_cost_usd": estimated_cost_usd,
        "current_spend_usd": round(float(new_total), 4),
        "monthly_budget_usd": monthly_budget_usd,
    }
