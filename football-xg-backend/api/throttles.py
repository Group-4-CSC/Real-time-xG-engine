"""Throttles for endpoints that spend external provider quota."""

from rest_framework.throttling import AnonRateThrottle


class AIBurstThrottle(AnonRateThrottle):
    """Short window: stops rapid repeated calls."""

    scope = "ai_burst"


class AIDailyThrottle(AnonRateThrottle):
    """Daily cap per client: bounds provider usage and cost."""

    scope = "ai_daily"
