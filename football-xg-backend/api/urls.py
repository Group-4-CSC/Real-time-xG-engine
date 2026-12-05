from django.urls import path

from .views import (
    ai_match_summary,
    calculate_xg,
    health,
    login,
    matches,
    register,
)

urlpatterns = [
    path("health/", health, name="health"),
    path("auth/login/", login, name="login"),
    path("auth/register/", register, name="register"),
    path("matches/", matches, name="matches"),
    path("ai/match-summary/", ai_match_summary, name="ai_match_summary"),
    path("xg/calculate/", calculate_xg, name="calculate_xg"),
]
