from django.urls import path

from . import views

urlpatterns = [
    path("recurring-rules", views.RuleListCreateView.as_view(), name="recurring-rules"),
    path("recurring-rules/<uuid:rule_id>", views.RuleDetailView.as_view(), name="recurring-rule"),
    *[
        path(
            f"recurring-rules/<uuid:rule_id>/{action}",
            views.RuleActionView.as_view(action=action),
            name=f"recurring-rule-{action}",
        )
        for action in ("pause", "resume", "end")
    ],
    path("upcoming", views.UpcomingListView.as_view(), name="upcoming"),
    path("upcoming/<uuid:item_id>/confirm", views.ConfirmView.as_view(), name="upcoming-confirm"),
    path("upcoming/<uuid:item_id>/skip", views.SkipView.as_view(), name="upcoming-skip"),
]
