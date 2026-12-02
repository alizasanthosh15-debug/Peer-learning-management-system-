from django.contrib import admin

from .models import Category, Review, SessionRequest, Skill, SkillOffer, UserFile


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "category")
    list_filter = ("category",)
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(SkillOffer)
class SkillOfferAdmin(admin.ModelAdmin):
    list_display = ("skill", "teacher", "level", "duration_minutes", "created_at")
    list_filter = ("level", "duration_minutes")
    search_fields = ("skill__name", "skill__category__name", "teacher__username")
    raw_id_fields = ("teacher", "skill")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)


@admin.register(SessionRequest)
class SessionRequestAdmin(admin.ModelAdmin):
    list_display = (
        "offer", "learner", "session_date", "session_time", "mode", "status", "created_at"
    )
    list_filter = ("mode", "status", "session_date")
    search_fields = (
        "offer__skill__name", "offer__teacher__username", "learner__username"
    )
    raw_id_fields = ("learner", "offer")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("session_request", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = (
        "comment", "session_request__learner__username",
        "session_request__offer__teacher__username",
        "session_request__offer__skill__name",
    )
    raw_id_fields = ("session_request",)
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)


@admin.register(UserFile)
class UserFileAdmin(admin.ModelAdmin):
    list_display = ("original_name", "file_type", "file_size", "owner", "uploaded_at")
    list_filter = ("file_type", "uploaded_at")
    search_fields = (
        "original_name", "owner__username",
        "session_request__learner__username",
        "session_request__offer__skill__name",
    )
    raw_id_fields = ("owner", "session_request")
    readonly_fields = ("uploaded_at",)
    ordering = ("-uploaded_at",)


# Titles shown on the admin pages
admin.site.site_title = "PeerLearn Admin"
admin.site.index_title = "Manage PeerLearn data"
