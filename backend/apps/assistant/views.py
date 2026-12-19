"""Help assistant API: answers "how do I…" questions about using the app."""

from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.households.access import HouseholdScopedMixin

from . import matcher


class AskSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=500, trim_whitespace=True)


class AssistantView(HouseholdScopedMixin, APIView):
    """GET: starter topics. POST {question}: an answer with a link to the right page."""

    required_permissions = {"GET": "household.view", "POST": "household.view"}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    def _can(self, request):
        return request.membership.has_perm

    @extend_schema(operation_id="assistant_topics", responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        can = self._can(request)
        return Response({"suggestions": [matcher.ref(t) for t in matcher.suggestions(can)]})

    @extend_schema(
        operation_id="assistant_ask",
        request=AskSerializer,
        responses=inline_serializer(
            "AssistantAnswer",
            {
                "answer": serializers.CharField(),
                "topic": serializers.DictField(allow_null=True),
                "related": serializers.ListField(child=serializers.DictField()),
                "source": serializers.CharField(),
            },
        ),
    )
    def post(self, request, household_id):
        s = AskSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(matcher.answer(s.validated_data["question"], self._can(request)))
