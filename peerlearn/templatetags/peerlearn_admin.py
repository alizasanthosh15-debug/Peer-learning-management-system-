from django import template
from django.apps import apps
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.urls import reverse

from ..models import Category, SessionRequest, Skill, SkillOffer

register = template.Library()

STATUS_KEYS = ("pending", "accepted", "declined", "completed")


@register.simple_tag
def admin_model_count(app_label, model_name):
    model = apps.get_model(app_label, model_name)
    return model._default_manager.count()


def _can_view(user, app_label, model_name):
    return user.has_perm(f"{app_label}.view_{model_name}") or user.has_perm(
        f"{app_label}.change_{model_name}"
    )


def _bar_widths(items):
    maximum = max((item["count"] for item in items), default=0)
    for item in items:
        item["width"] = round(item["count"] * 100 / maximum) if maximum else 0
    return items


def _display_name(user):
    return user.get_full_name() or user.get_username()


@register.simple_tag
def admin_dashboard_data(user):
    summary_cards = []
    summary_models = (
        ("auth", "user", "Total Users", get_user_model()),
        ("peerlearn", "skill", "Total Skills", Skill),
        ("peerlearn", "skilloffer", "Total Skill Offers", SkillOffer),
        ("peerlearn", "sessionrequest", "Total Session Requests", SessionRequest),
    )
    for app_label, model_name, label, model in summary_models:
        if _can_view(user, app_label, model_name):
            summary_cards.append(
                {"label": label, "count": model._default_manager.count()}
            )

    status_chart = []
    if _can_view(user, "peerlearn", "sessionrequest"):
        counts = {
            row["status"]: row["total"]
            for row in SessionRequest.objects.filter(status__in=STATUS_KEYS)
            .order_by()
            .values("status")
            .annotate(total=Count("pk"))
        }
        status_labels = dict(SessionRequest.STATUS_CHOICES)
        status_chart = _bar_widths(
            [
                {
                    "key": key,
                    "label": status_labels[key],
                    "count": counts.get(key, 0),
                }
                for key in STATUS_KEYS
            ]
        )

    category_chart = []
    if _can_view(user, "peerlearn", "skill") and _can_view(
        user, "peerlearn", "category"
    ):
        category_chart = _bar_widths(
            [
                {"label": category.name, "count": category.skill_count}
                for category in Category.objects.annotate(
                    skill_count=Count("skills")
                ).order_by("name")
            ]
        )

    recent_requests = []
    if _can_view(user, "peerlearn", "sessionrequest"):
        recent_requests = [
            {
                "learner": _display_name(item.learner),
                "teacher": _display_name(item.offer.teacher),
                "skill": item.offer.skill.name,
                "session_date": item.session_date,
                "session_time": item.session_time,
                "status": item.get_status_display(),
                "status_key": item.status,
                "url": reverse(
                    "admin:peerlearn_sessionrequest_change", args=(item.pk,)
                ),
            }
            for item in SessionRequest.objects.select_related(
                "learner", "offer__teacher", "offer__skill"
            ).order_by("-created_at", "-pk")[:5]
        ]

    recent_offers = []
    if _can_view(user, "peerlearn", "skilloffer"):
        recent_offers = [
            {
                "skill": item.skill.name,
                "teacher": _display_name(item.teacher),
                "level": item.get_level_display(),
                "duration": item.duration_minutes,
                "created_at": item.created_at,
                "url": reverse("admin:peerlearn_skilloffer_change", args=(item.pk,)),
            }
            for item in SkillOffer.objects.select_related(
                "teacher", "skill"
            ).order_by("-created_at", "-pk")[:5]
        ]

    return {
        "summary_cards": summary_cards,
        "status_chart": status_chart,
        "category_chart": category_chart,
        "recent_requests": recent_requests,
        "recent_offers": recent_offers,
    }
