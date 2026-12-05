"""Throttles for endpoints that spend external provider quota."""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AIBurstThrottle(UserRateThrottle):
    """Short window: stops rapid repeated calls."""

    scope = "ai_burst"


class AIDailyThrottle(UserRateThrottle):
    """Daily cap per client: bounds provider usage and cost."""

    scope = "ai_daily"


class LoginThrottle(AnonRateThrottle):
    """Limit online password guessing."""

    scope = "login"
