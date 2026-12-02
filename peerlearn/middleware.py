"""
Session and cookie tracking.

SESSION (stored on the server, linked to the logged-in user):
    recent_pages : the last 5 PeerLearn pages the user opened
    page_views   : how many pages they have opened in this login session
    Django's logout() deletes the whole session, so both disappear on logout.

COOKIES (stored in the browser, NON-sensitive only, never passwords):
    peerlearn_last_page    : name of the last page visited         (kept 30 days)
    peerlearn_last_visit   : time of the last visit, as a number   (kept 30 days)
    peerlearn_visit_active : exists only while the browser stays open
                             (its absence means "this is a new visit")
"""
import time

from django.conf import settings
from django.utils import timezone

# Only these named pages are tracked. The names come from urls.py.
PAGE_TITLES = {
    "home": "Home",
    "skills": "Explore Skills",
    "session": "Book / Offer Session",
    "dashboard": "My Dashboard",
    "files": "My Files",
}

LAST_PAGE_COOKIE = "peerlearn_last_page"
LAST_VISIT_COOKIE = "peerlearn_last_visit"
VISIT_ACTIVE_COOKIE = "peerlearn_visit_active"
COOKIE_MAX_AGE = 30 * 24 * 60 * 60        # 30 days, in seconds
RECENT_PAGES_LIMIT = 5


class ActivityMiddleware:
    """Runs on every request. It records the page AFTER the view has produced the response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        match = getattr(request, "resolver_match", None)
        page = match.url_name if match else None

        # Only track successful GET requests for the pages listed above
        if request.method != "GET" or response.status_code != 200 or page not in PAGE_TITLES:
            return response

        if request.user.is_authenticated:
            self.remember_in_session(request, page)
        self.set_cookies(response, page)
        return response

    @staticmethod
    def cookie_options(max_age):
        return {
            "max_age": max_age,                          # None = deleted when the browser closes
            "httponly": True,                            # JavaScript cannot read it
            "samesite": "Lax",                           # not sent with cross-site requests
            "secure": settings.SESSION_COOKIE_SECURE,    # https only when the site is deployed
        }

    def set_cookies(self, response, page):
        response.set_cookie(LAST_PAGE_COOKIE, page, **self.cookie_options(COOKIE_MAX_AGE))
        response.set_cookie(LAST_VISIT_COOKIE, str(int(time.time())), **self.cookie_options(COOKIE_MAX_AGE))
        response.set_cookie(VISIT_ACTIVE_COOKIE, "1", **self.cookie_options(None))

    @staticmethod
    def remember_in_session(request, page):
        recent = request.session.get("recent_pages", [])
        entry = {
            "name": page,
            "title": PAGE_TITLES[page],
            "when": timezone.localtime().strftime("%d %b %Y, %H:%M"),
        }
        if recent and recent[0].get("name") == page:
            recent[0] = entry                            # same page again: just refresh the time
        else:
            recent.insert(0, entry)
        request.session["recent_pages"] = recent[:RECENT_PAGES_LIMIT]
        request.session["page_views"] = request.session.get("page_views", 0) + 1
