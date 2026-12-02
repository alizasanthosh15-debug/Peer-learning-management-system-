"""URL routing for the app. Every route has a name, used by {% url 'name' %} in templates."""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("skills/", views.skills_list, name="skills"),
    path("api/skills/", views.skills_api, name="skills_api"),
    path("skills/add/", views.skill_create, name="skill_create"),
    path("skills/<int:pk>/edit/", views.skill_update, name="skill_update"),
    path("skills/<int:pk>/delete/", views.skill_delete, name="skill_delete"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/add/", views.category_add, name="category_add"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("skill-catalog/", views.skill_catalog_list, name="skill_catalog_list"),
    path("skill-catalog/add/", views.skill_catalog_add, name="skill_catalog_add"),
    path("skill-catalog/<int:pk>/edit/", views.skill_catalog_edit, name="skill_catalog_edit"),
    path("skill-catalog/<int:pk>/delete/", views.skill_catalog_delete, name="skill_catalog_delete"),
    path("reviews/", views.review_list, name="review_list"),
    path("reviews/add/", views.review_add, name="review_add"),
    path("reviews/<int:pk>/edit/", views.review_edit, name="review_edit"),
    path("reviews/<int:pk>/delete/", views.review_delete, name="review_delete"),
    path("session/", views.session_booking, name="session"),
    path(
        "skills/<int:offer_id>/request/",
        views.session_request_create,
        name="session_request_create",
    ),
    path(
        "session-requests/incoming/",
        views.incoming_session_requests,
        name="incoming_session_requests",
    ),
    path(
        "session-requests/mine/",
        views.my_session_requests,
        name="my_session_requests",
    ),
    path(
        "session-requests/<int:pk>/edit/",
        views.session_request_edit,
        name="session_request_edit",
    ),
    path(
        "session-requests/<int:pk>/cancel/",
        views.session_request_cancel,
        name="session_request_cancel",
    ),
    path(
        "session-requests/<int:pk>/conversation/",
        views.session_request_conversation,
        name="session_request_conversation",
    ),
    path(
        "session-requests/<int:pk>/<str:action>/",
        views.session_request_update,
        name="session_request_update",
    ),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("manage/", views.admin_dashboard, name="admin_dashboard"),
    path("files/", views.files_page, name="files"),
    path("files/<int:pk>/download/", views.file_download, name="file_download"),
    path("files/<int:pk>/edit/", views.file_edit, name="file_edit"),
    path("files/<int:pk>/delete/", views.file_delete, name="file_delete"),
    path("signup/", views.signup, name="signup"),
    path("login/", views.RoleLoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
