
from Analytics.xg_model import compute_xg
from rest_framework import serializers
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.throttling import AnonRateThrottle

from .throttles import AIBurstThrottle, AIDailyThrottle, LoginThrottle
from .auth import LoginSerializer, RegistrationSerializer, login_payload

from .ai_summary import (
    AIProviderError,
    SummaryInputSerializer,
    generate_summary,
    generate_fallback_summary,
)
from .matches import MatchDatabaseError, fetch_matches


class ShotXGInputSerializer(serializers.Serializer):
    x = serializers.FloatField(min_value=0, max_value=100)
    y = serializers.FloatField(min_value=0, max_value=100)
    body_part = serializers.ChoiceField(
        choices=("left_foot", "right_foot", "head", "other")
    )
    outcome = serializers.ChoiceField(
        choices=("goal", "saved", "blocked", "off_target", "post")
    )
    statsbomb_xg = serializers.FloatField(
        required=False, allow_null=True, min_value=0, max_value=1
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    serializer = LoginSerializer(
        data=request.data, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    return Response(login_payload(serializer.validated_data))


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def register(request):
    serializer = RegistrationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    return Response(
        login_payload({"user": user}),
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def matches(request):
    try:
        return Response(fetch_matches())
    except MatchDatabaseError:
        return Response(
            {"detail": "Match data is temporarily unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


@api_view(["POST"])
@permission_classes([AllowAny])
def calculate_xg(request):
    serializer = ShotXGInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    shot = {
        field: serializer.validated_data[field]
        for field in ("x", "y", "body_part", "outcome")
    }

    xg = compute_xg(shot)

    if xg is None:
        return Response({
            "xg": None,
            "xg_status": "unsupported"
        })

    return Response({
        "xg": round(xg, 4),
        "xg_status": "computed"
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([AnonRateThrottle, AIBurstThrottle, AIDailyThrottle])
def ai_match_summary(request):
    serializer = SummaryInputSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        summary = generate_summary(serializer.validated_data)

    except RuntimeError as exc:
        response = Response({
            "summary": generate_fallback_summary(
                serializer.validated_data
            ),
            "is_placeholder": False,
            "is_fallback": True,
            "source": "fallback",
        })
        if isinstance(exc, AIProviderError):
            response["X-AI-Request-ID"] = exc.request_id
        return response

    return Response({
        "summary": summary,
        "is_placeholder": False,
        "is_fallback": False,
        "source": "ai",
    })
