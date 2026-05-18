"""指数时间衰减模型."""

import math
from datetime import datetime


def compute_decay_score(
    raw_score: float,
    event_date: datetime,
    current_date: datetime | None = None,
    half_life_days: float = 30.0,
) -> float:
    """对原始相似度得分应用指数时间衰减.

    Args:
        raw_score: 向量检索的原始相似度得分.
        event_date: 记忆事件发生的日期.
        current_date: 当前日期，默认为现在.
        half_life_days: 半衰期（天），默认 30 天.

    Returns:
        衰减后的得分 = raw_score * e^(-λ × days)
        其中 λ = ln(2) / half_life_days
    """
    if current_date is None:
        current_date = datetime.now()

    days_elapsed = (current_date - event_date).days
    decay_factor = math.log(2) / half_life_days
    return raw_score * math.exp(-decay_factor * days_elapsed)
