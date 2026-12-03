from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.analytics import ModelPricing


def compute_event_cost(
    db: Session,
    workspace_id: Optional[str],
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Compute cost using the latest versioned ModelPricing for workspace (or global fallback)."""
    if input_tokens == 0 and output_tokens == 0:
        return 0.0

    rate: Optional[ModelPricing] = None
    if workspace_id is not None:
        rate = db.scalar(
            select(ModelPricing)
            .where(ModelPricing.workspace_id == workspace_id, ModelPricing.model == model)
            .order_by(ModelPricing.version.desc())
            .limit(1)
        )
    if rate is None:
        rate = db.scalar(
            select(ModelPricing)
            .where(ModelPricing.workspace_id.is_(None), ModelPricing.model == model)
            .order_by(ModelPricing.version.desc())
            .limit(1)
        )
    if rate is None:
        return 0.0

    cost = (input_tokens / 1000.0) * rate.input_cost_per_1k + (output_tokens / 1000.0) * rate.output_cost_per_1k
    return round(cost, 6)
