"""Main URL configuration. It hands every normal URL over to the app's urls.py."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    # /admin/login/ now sends people to our own login page (with the Student / Admin switch)
    path("admin/login/", RedirectView.as_view(pattern_name="login", query_string=True)),
    path("admin/", admin.site.urls),
    path("", include("peerlearn.urls")),   # Step 10 in the PDF
]
