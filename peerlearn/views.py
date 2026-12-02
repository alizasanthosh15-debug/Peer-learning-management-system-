"""
Views: one function per page / action. Each view receives a request,
does the work (read or save data), and returns a rendered template.
"""
import os
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.db.models.deletion import RestrictedError
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .forms import (
    ALLOWED_UPLOADS, CategoryForm, RoleAuthenticationForm, SignUpForm,
    OfferSessionRequestForm, ReviewForm, SessionMessageForm, SessionRequestForm,
    SkillForm, SkillOfferForm, UploadFileForm,
    UserFileEditForm,
)
from .middleware import LAST_PAGE_COOKIE, LAST_VISIT_COOKIE, PAGE_TITLES, VISIT_ACTIVE_COOKIE
from .models import (
    CATEGORY_CHOICES, Category, Review, SessionMessage, SessionRequest, Skill,
    SkillOffer, UserFile,
)


def get_welcome_back(request):
    """
    Reads the visit cookies and returns where a RETURNING visitor stopped last time.
    Cookie values come from the browser, so they are checked before they are used.
    """
    last_page = request.COOKIES.get(LAST_PAGE_COOKIE, "")
    last_visit = request.COOKIES.get(LAST_VISIT_COOKIE, "")

    if request.COOKIES.get(VISIT_ACTIVE_COOKIE):      # browser still open: not a new visit
        return None
    if last_page not in PAGE_TITLES or last_page == "home" or not last_visit.isdigit():
        return None
    try:
        when = datetime.fromtimestamp(int(last_visit), tz=timezone.get_current_timezone())
    except (ValueError, OverflowError, OSError):
        return None
    return {"name": last_page, "title": PAGE_TITLES[last_page], "when": when}


def home(request):
    """Home page: the newest skill offers and the total, both read from the database."""
    context = {
        # 3 newest offers (the [:3] becomes LIMIT 3 in SQL)
        "recent_offers": SkillOffer.objects.order_by("-created_at", "-id")[:3],
        # how many offers exist in total (SELECT COUNT(*) ...)
        "offer_count": SkillOffer.objects.count(),
        # read from the cookies (None for first-time visitors)
        "welcome_back": get_welcome_back(request),
    }
    return render(request, "peerlearn/home.html", context)


# ---------------------------------------------------------------------------
# Explore Skills: Read (list) + Create / Update / Delete
# ---------------------------------------------------------------------------
def skills_list(request):
    """Show skill offers, with a normal GET-filtered fallback when JavaScript is off."""
    context = {
        "offers": _filter_skill_offers(request),
        # "Featured" = the three newest offers that have a description.
        "featured_offers": SkillOffer.objects.exclude(description="")
                                                  .select_related("teacher", "skill", "skill__category")
                                                  .order_by("-id")[:3],
        "categories": Category.objects.all(),
        "search_query": request.GET.get("q", "").strip(),
        "selected_category": request.GET.get("category", ""),
    }
    return render(request, "peerlearn/skills.html", context)


def _filter_skill_offers(request):
    offers = SkillOffer.objects.select_related("teacher", "skill", "skill__category")
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()

    if query:
        offers = offers.filter(
            Q(skill__name__icontains=query)
            | Q(skill__category__name__icontains=query)
            | Q(description__icontains=query)
            | Q(teacher__username__icontains=query)
        )
    if category_id:
        try:
            category_id = int(category_id)
        except ValueError:
            return offers.none()
        offers = offers.filter(skill__category_id=category_id)
    return offers


@require_http_methods(["GET"])
def skills_api(request):
    """Return matching public SkillOffers as JSON for the Explore Skills search."""
    results = []
    for offer in _filter_skill_offers(request):
        can_manage = request.user.is_authenticated and (
            request.user.is_staff or request.user.pk == offer.teacher_id
        )
        can_request = (
            request.user.is_authenticated
            and not request.user.is_staff
            and request.user.pk != offer.teacher_id
        )
        results.append(
            {
                "id": offer.pk,
                "skill_id": offer.skill_id,
                "skill": offer.skill.name,
                "category_id": offer.skill.category_id,
                "category": offer.skill.category.name,
                "teacher": offer.student_name,
                "level": offer.get_level_display(),
                "duration": offer.get_duration_minutes_display(),
                "time_credits": offer.time_credits,
                "description": offer.description,
                "edit_url": reverse("skill_update", args=[offer.pk]) if can_manage else None,
                "delete_url": reverse("skill_delete", args=[offer.pk]) if can_manage else None,
                "request_url": (
                    reverse("session_request_create", args=[offer.pk])
                    if can_request else None
                ),
            }
        )
    return JsonResponse({"results": results})


# ---------------------------------------------------------------------------
# Categories: students can view; only staff can add, edit or delete.
# ---------------------------------------------------------------------------
@login_required
def category_list(request):
    return render(
        request,
        "peerlearn/category_list.html",
        {"categories": Category.objects.all()},
    )


@login_required
@require_http_methods(["GET", "POST"])
def category_add(request):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can add categories.")

    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Category added.")
            return redirect("category_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = CategoryForm()

    return render(
        request,
        "peerlearn/category_form.html",
        {"form": form, "heading": "Add Category", "submit_label": "Add category"},
    )


@login_required
@require_http_methods(["GET", "POST"])
def category_edit(request, pk):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can edit categories.")
    category = get_object_or_404(Category, pk=pk)

    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, "Category updated.")
            return redirect("category_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = CategoryForm(instance=category)

    return render(
        request,
        "peerlearn/category_form.html",
        {"form": form, "heading": "Edit Category", "submit_label": "Save changes"},
    )


@login_required
@require_http_methods(["GET", "POST"])
def category_delete(request, pk):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can delete categories.")
    category = get_object_or_404(Category, pk=pk)

    if request.method == "POST":
        try:
            category.delete()
        except RestrictedError:
            messages.error(request, "This category is used by a skill and cannot be deleted.")
        else:
            messages.success(request, "Category deleted.")
        return redirect("category_list")

    return render(
        request,
        "peerlearn/category_confirm_delete.html",
        {"category": category},
    )


# ---------------------------------------------------------------------------
# Skill catalog: students can view; only staff can add, edit or delete.
# ---------------------------------------------------------------------------
@login_required
def skill_catalog_list(request):
    return render(
        request,
        "peerlearn/skill_list.html",
        {"skills": Skill.objects.select_related("category").all()},
    )


@login_required
@require_http_methods(["GET", "POST"])
def skill_catalog_add(request):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can add skills.")

    if request.method == "POST":
        form = SkillForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Skill added.")
            return redirect("skill_catalog_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = SkillForm()

    return render(
        request,
        "peerlearn/skill_management_form.html",
        {
            "form": form,
            "heading": "Add Skill",
            "submit_label": "Add skill",
            "categories_available": Category.objects.exists(),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def skill_catalog_edit(request, pk):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can edit skills.")
    skill = get_object_or_404(Skill, pk=pk)

    if request.method == "POST":
        form = SkillForm(request.POST, instance=skill)
        if form.is_valid():
            form.save()
            messages.success(request, "Skill updated.")
            return redirect("skill_catalog_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = SkillForm(instance=skill)

    return render(
        request,
        "peerlearn/skill_management_form.html",
        {
            "form": form,
            "heading": "Edit Skill",
            "submit_label": "Save changes",
            "categories_available": Category.objects.exists(),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def skill_catalog_delete(request, pk):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only administrators can delete skills.")
    skill = get_object_or_404(Skill, pk=pk)

    if request.method == "POST":
        try:
            skill.delete()
        except RestrictedError:
            messages.error(request, "This skill has existing offers and cannot be deleted.")
        else:
            messages.success(request, "Skill deleted.")
        return redirect("skill_catalog_list")

    return render(
        request,
        "peerlearn/skill_management_confirm_delete.html",
        {"skill": skill},
    )


@login_required
@require_http_methods(["GET", "POST"])
def skill_create(request):
    """CREATE: add a new skill offer owned by the logged-in user."""
    if request.method == "POST":
        form = SkillOfferForm(request.POST, user=request.user)
        if form.is_valid():
            offer = form.save(commit=False)      # build the object but don't save yet
            offer.teacher = request.user
            offer.save()
            messages.success(request, "Your skill has been added.")
            return redirect("skills")
        messages.error(request, "Please correct the errors below.")
    else:
        form = SkillOfferForm(user=request.user)
    context = {"form": form, "heading": "Offer a skill", "submit_label": "Add skill"}
    return render(request, "peerlearn/skill_form.html", context)


def _get_manageable_skill_offer(request, pk):
    offers = SkillOffer.objects.all()
    if not request.user.is_staff:
        offers = offers.filter(teacher=request.user)
    return get_object_or_404(offers, pk=pk)


@login_required
@require_http_methods(["GET", "POST"])
def skill_update(request, pk):
    """UPDATE: owners and staff can edit; students cannot edit another person's offer."""
    offer = _get_manageable_skill_offer(request, pk)
    if request.method == "POST":
        form = SkillOfferForm(request.POST, instance=offer, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Skill updated.")
            return redirect("skills")
        messages.error(request, "Please correct the errors below.")
    else:
        form = SkillOfferForm(instance=offer, user=request.user)
    context = {"form": form, "heading": "Edit skill", "submit_label": "Save changes"}
    return render(request, "peerlearn/skill_form.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def skill_delete(request, pk):
    """DELETE: GET confirms; POST removes an offer owned by the user or managed by staff."""
    offer = _get_manageable_skill_offer(request, pk)
    if request.method == "POST":
        try:
            offer.delete()
        except RestrictedError:
            messages.error(request, "This offer has existing session requests and cannot be deleted.")
        else:
            messages.success(request, "Skill offer deleted.")
        return redirect("skills")
    return render(request, "peerlearn/skill_confirm_delete.html", {"offer": offer})


# ---------------------------------------------------------------------------
# Reviews: learners review their own completed sessions; staff manage all.
# ---------------------------------------------------------------------------
@login_required
def review_list(request):
    eligible_sessions = SessionRequest.objects.filter(
        status="completed",
        review__isnull=True,
    )
    if not request.user.is_staff:
        eligible_sessions = eligible_sessions.filter(learner=request.user)

    return render(
        request,
        "peerlearn/review_list.html",
        {
            "reviews": Review.objects.select_related(
                "session_request__learner",
                "session_request__offer__teacher",
                "session_request__offer__skill",
            ),
            "can_add_review": eligible_sessions.exists(),
            "star_values": range(1, 6),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def review_add(request):
    if request.method == "POST":
        form = ReviewForm(request.POST, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Review added.")
            return redirect("review_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = ReviewForm(
            user=request.user,
            initial={"session_request": request.GET.get("session_request", "")},
        )

    return render(
        request,
        "peerlearn/review_form.html",
        {
            "form": form,
            "heading": "Add Review",
            "submit_label": "Submit Review",
            "eligible_sessions_available": form.fields["session_request"].queryset.exists(),
        },
    )


def _get_manageable_review(request, pk):
    reviews = Review.objects.all()
    if not request.user.is_staff:
        reviews = reviews.filter(session_request__learner=request.user)
    return get_object_or_404(reviews, pk=pk)


@login_required
@require_http_methods(["GET", "POST"])
def review_edit(request, pk):
    review = _get_manageable_review(request, pk)
    if request.method == "POST":
        form = ReviewForm(request.POST, instance=review, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Review updated.")
            return redirect("review_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = ReviewForm(instance=review, user=request.user)

    return render(
        request,
        "peerlearn/review_form.html",
        {
            "form": form,
            "heading": "Edit Review",
            "submit_label": "Save changes",
            "review": review,
            "eligible_sessions_available": True,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def review_delete(request, pk):
    review = _get_manageable_review(request, pk)
    if request.method == "POST":
        review.delete()
        messages.success(request, "Review deleted.")
        return redirect("review_list")

    return render(
        request,
        "peerlearn/review_confirm_delete.html",
        {"review": review},
    )


# ---------------------------------------------------------------------------
# Book / Offer Session
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def session_request_create(request, offer_id):
    """Create a pending booking tied to the selected offer and current learner."""
    offer = get_object_or_404(
        SkillOffer.objects.select_related("teacher", "skill", "skill__category"),
        pk=offer_id,
    )
    if request.user.is_staff:
        messages.error(request, "Only student accounts can request a session.")
        return redirect("skills")
    if offer.teacher_id == request.user.pk:
        messages.error(request, "You cannot request a session from your own offer.")
        return redirect("skills")

    form = OfferSessionRequestForm(user=request.user, offer=offer)
    if request.method == "POST":
        form = OfferSessionRequestForm(request.POST, user=request.user, offer=offer)
        if form.is_valid():
            session_request = form.save(commit=False)
            session_request.learner = request.user
            session_request.offer = offer
            session_request.status = "pending"
            session_request.save()
            messages.success(request, "Your session request has been sent.")
            return redirect("dashboard")
        messages.error(request, "Please correct the highlighted fields and try again.")

    return render(
        request,
        "peerlearn/session_request_form.html",
        {"form": form, "offer": offer},
    )


@login_required
@require_http_methods(["GET"])
def incoming_session_requests(request):
    """Show requests made for skill offers owned by the logged-in user."""
    status_filter = request.GET.get("status", "").strip()
    valid_statuses = dict(SessionRequest.STATUS_CHOICES)
    if status_filter not in valid_statuses:
        status_filter = ""

    incoming_requests = (
        SessionRequest.objects.filter(offer__teacher=request.user)
        .select_related("learner", "offer__skill")
        .prefetch_related("files")
    )
    if status_filter:
        incoming_requests = incoming_requests.filter(status=status_filter)

    return render(
        request,
        "peerlearn/incoming_session_requests.html",
        {
            "incoming_requests": incoming_requests,
            "status_filter": status_filter,
            "status_choices": SessionRequest.STATUS_CHOICES,
        },
    )


@login_required
@require_http_methods(["GET"])
def my_session_requests(request):
    """Show only session requests created by the logged-in learner."""
    session_requests = (
        SessionRequest.objects.filter(learner=request.user)
        .select_related("offer__teacher", "offer__skill", "review")
        .prefetch_related("files")
    )
    return render(
        request,
        "peerlearn/my_session_requests.html",
        {"session_requests": session_requests},
    )


@login_required
@require_http_methods(["GET", "POST"])
def session_request_edit(request, pk):
    """Let a learner edit their own pending request."""
    session_request = get_object_or_404(
        SessionRequest.objects.select_related("offer__teacher", "offer__skill"),
        pk=pk,
        learner=request.user,
        status="pending",
    )
    form = OfferSessionRequestForm(
        request.POST if request.method == "POST" else None,
        instance=session_request,
        user=request.user,
        offer=session_request.offer,
    )
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Session request updated.")
            return redirect("my_session_requests")
        messages.error(request, "Please correct the highlighted fields and try again.")

    return render(
        request,
        "peerlearn/session_request_form.html",
        {
            "form": form,
            "offer": session_request.offer,
            "editing": True,
            "session_request": session_request,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def session_request_cancel(request, pk):
    """Confirm and cancel only the logged-in learner's pending request."""
    session_request = get_object_or_404(
        SessionRequest.objects.select_related("offer__skill"),
        pk=pk,
        learner=request.user,
        status="pending",
    )
    if request.method == "POST":
        updated = SessionRequest.objects.filter(
            pk=session_request.pk,
            learner=request.user,
            status="pending",
        ).update(status="cancelled")
        if not updated:
            messages.error(request, "This request is no longer pending.")
        else:
            messages.success(request, "Session request cancelled.")
        return redirect("my_session_requests")

    return render(
        request,
        "peerlearn/session_request_confirm_cancel.html",
        {"session_request": session_request},
    )


@login_required
@require_http_methods(["GET", "POST"])
def session_request_conversation(request, pk):
    """Show the original request and append-only messages for its participants."""
    session_request = get_object_or_404(
        SessionRequest.objects.select_related(
            "learner", "offer__teacher", "offer__skill"
        ).prefetch_related("messages__sender", "files"),
        pk=pk,
    )
    if request.user.pk not in (
        session_request.learner_id,
        session_request.offer.teacher_id,
    ):
        raise Http404("Session request not found.")

    if request.method == "POST":
        form = SessionMessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.session_request = session_request
            message.sender = request.user
            message.save()
            messages.success(request, "Your message was sent.")
            return redirect("session_request_conversation", pk=session_request.pk)
        messages.error(request, "Please correct the highlighted message and try again.")
    else:
        form = SessionMessageForm()

    return render(
        request,
        "peerlearn/session_conversation.html",
        {
            "session_request": session_request,
            "thread_messages": session_request.messages.all(),
            "form": form,
        },
    )


@login_required
@require_http_methods(["POST"])
def session_request_update(request, pk, action):
    """Accept or decline a pending request, only as its offer's teacher."""
    session_request = get_object_or_404(
        SessionRequest.objects.select_related("learner", "offer"),
        pk=pk,
    )

    if session_request.learner_id == request.user.pk:
        if action == "complete":
            messages.error(request, "Learners cannot mark their own requests as completed.")
        else:
            messages.error(request, "Learners cannot accept or decline their own requests.")
        return redirect("incoming_session_requests")
    if session_request.offer.teacher_id != request.user.pk:
        messages.error(request, "Only the teacher who owns this offer can respond.")
        return redirect("incoming_session_requests")

    transitions = {
        "accept": ("pending", "accepted"),
        "decline": ("pending", "declined"),
        "complete": ("accepted", "completed"),
    }
    transition = transitions.get(action)
    if transition is None:
        messages.error(request, "Choose a valid session request action.")
        return redirect("incoming_session_requests")
    required_status, new_status = transition
    if session_request.status != required_status:
        if action == "complete":
            messages.error(request, "Only accepted requests can be marked as completed.")
        else:
            messages.error(request, "This session request is no longer pending.")
        return redirect("incoming_session_requests")

    updated = SessionRequest.objects.filter(
        pk=session_request.pk,
        offer__teacher_id=request.user.pk,
        status=required_status,
    ).exclude(learner_id=request.user.pk).update(status=new_status)
    if not updated:
        messages.error(request, "This request changed before your response could be saved.")
        return redirect("incoming_session_requests")

    if action == "complete":
        messages.success(request, "Session marked as completed.")
    else:
        messages.success(request, f"Session request {new_status}.")
    return redirect("incoming_session_requests")


@login_required
def session_booking(request):
    """Save the session form to the database and list the user's own requests."""
    if request.method == "POST":
        form = SessionRequestForm(request.POST)
        if form.is_valid():
            session_request = form.save(commit=False)
            session_request.learner = request.user
            if not getattr(session_request, "offer_id", None):
                return redirect("session")
            session_request.save()
            messages.success(request, "Your session request has been saved.")
            return redirect("session")
    else:
        initial = {
            "student_name": request.user.get_full_name() or request.user.username,
            "email": request.user.email,
        }
        # "Book this skill" buttons link here as /session/?skill=<id> to pre-fill the form.
        skill_id = request.GET.get("skill", "")
        if skill_id.isdigit():
            offer = SkillOffer.objects.filter(pk=int(skill_id)).first()
            if offer:
                initial.update(
                    skill=offer.skill_name,
                    category=offer.category,
                    duration_minutes=offer.duration_minutes,
                )
        form = SessionRequestForm(initial=initial)

    context = {
        "form": form,
        "my_requests": SessionRequest.objects.filter(learner=request.user),
        # every distinct skill name in the database, used for the suggestion list
        "skill_names": SkillOffer.objects.select_related("skill")
                                         .values_list("skill__name", flat=True)
                                         .distinct(),
    }
    return render(request, "peerlearn/session.html", context)


# ---------------------------------------------------------------------------
# Student dashboard: ONLY the logged-in student's own records
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    context = {
        # filter(owner=request.user) is what keeps other students' data out
        "my_offers": SkillOffer.objects.filter(teacher=request.user),
        "my_requests": SessionRequest.objects.filter(learner=request.user),
        # information kept in the user's session by ActivityMiddleware
        "recent_pages": [e for e in request.session.get("recent_pages", []) if e.get("name") in PAGE_TITLES],
        "page_views": request.session.get("page_views", 0),
        "session_minutes": settings.SESSION_COOKIE_AGE // 60,
    }
    return render(request, "peerlearn/dashboard.html", context)


@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        return HttpResponseForbidden("Only staff users can access the admin dashboard.")

    counts = [
        {
            "label": "Categories",
            "count": Category.objects.count(),
            "url": reverse("admin:peerlearn_category_changelist"),
        },
        {
            "label": "Skills",
            "count": Skill.objects.count(),
            "url": reverse("admin:peerlearn_skill_changelist"),
        },
        {
            "label": "Skill Offers",
            "count": SkillOffer.objects.count(),
            "url": reverse("admin:peerlearn_skilloffer_changelist"),
        },
        {
            "label": "Session Requests",
            "count": SessionRequest.objects.count(),
            "url": reverse("admin:peerlearn_sessionrequest_changelist"),
        },
        {
            "label": "Reviews",
            "count": Review.objects.count(),
            "url": reverse("admin:peerlearn_review_changelist"),
        },
        {
            "label": "Uploaded Files",
            "count": UserFile.objects.count(),
            "url": reverse("admin:peerlearn_userfile_changelist"),
        },
    ]
    recent_records = [
        ("Categories", Category.objects.order_by("-id")[:3]),
        ("Skills", Skill.objects.order_by("-id")[:3]),
        (
            "Skill Offers",
            SkillOffer.objects.select_related("skill", "teacher").order_by("-created_at")[:3],
        ),
        (
            "Session Requests",
            SessionRequest.objects.select_related("learner", "offer__skill")
            .order_by("-created_at")[:3],
        ),
        (
            "Reviews",
            Review.objects.select_related("session_request__learner", "session_request__offer__skill")
            .order_by("-created_at")[:3],
        ),
        (
            "Uploaded Files",
            UserFile.objects.select_related("owner").order_by("-uploaded_at")[:3],
        ),
    ]
    return render(
        request,
        "peerlearn/admin_dashboard.html",
        {"counts": counts, "recent_records": recent_records},
    )


# ---------------------------------------------------------------------------
# File upload and download
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def files_page(request):
    """GET: show the upload form and the user's own files. POST: validate and save an upload."""
    if request.method == "POST":
        form = UploadFileForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            upload = form.cleaned_data["file"]
            original_name = os.path.basename(upload.name.replace("\\", "/"))
            UserFile.objects.create(
                owner=request.user,
                file=upload,                                   # saved into MEDIA_ROOT
                original_name=original_name[:255],
                file_type=os.path.splitext(original_name)[1].lstrip(".").upper(),
                file_size=upload.size,
                session_request=form.cleaned_data["session_request"],
            )
            messages.success(request, f'"{original_name}" was uploaded successfully.')
        else:
            for error_list in form.errors.values():
                for error in error_list:
                    messages.error(request, error)
        return redirect("files")          # redirect so a refresh doesn't upload the file again

    files = UserFile.objects.select_related(
        "owner", "session_request__learner", "session_request__offer__teacher"
    ).all()
    if not request.user.is_staff:
        files = files.filter(
            Q(owner=request.user)
            | Q(session_request__learner=request.user)
            | Q(session_request__offer__teacher=request.user)
        ).distinct()
    context = {
        "form": UploadFileForm(
            user=request.user,
            initial={"session_request": request.GET.get("session_request", "")},
        ),
        "files": files,
        "max_size_mb": settings.MAX_UPLOAD_SIZE // (1024 * 1024),
        "max_bytes": settings.MAX_UPLOAD_SIZE,
        "allowed_extensions": ",".join(ext.lstrip(".") for ext in ALLOWED_UPLOADS),
        "staff_view": request.user.is_staff,
    }
    return render(request, "peerlearn/files.html", context)


def _get_accessible_user_file(request, pk):
    user_file = get_object_or_404(
        UserFile.objects.select_related("session_request__offer"),
        pk=pk,
    )
    is_session_participant = (
        user_file.session_request_id is not None
        and (
            user_file.session_request.learner_id == request.user.id
            or user_file.session_request.offer.teacher_id == request.user.id
        )
    )
    if (
        user_file.owner_id != request.user.id
        and not request.user.is_staff
        and not is_session_participant
    ):
        raise Http404("File not found.")
    return user_file


def _get_manageable_user_file(request, pk):
    user_file = get_object_or_404(UserFile, pk=pk)
    if user_file.owner_id != request.user.id and not request.user.is_staff:
        raise Http404("File not found.")
    return user_file


@login_required
@require_http_methods(["GET"])
def file_download(request, pk):
    """Download a file as its owner, staff, or a participant in its linked session."""
    user_file = _get_accessible_user_file(request, pk)
    try:
        stored_file = user_file.file.open("rb")
    except OSError:                               # the file was removed from the disk
        messages.error(request, "Sorry, that file is missing from the server.")
        return redirect("files")
    return FileResponse(stored_file, as_attachment=True, filename=user_file.original_name)


@login_required
@require_http_methods(["GET", "POST"])
def file_edit(request, pk):
    user_file = _get_manageable_user_file(request, pk)
    if request.method == "POST":
        form = UserFileEditForm(
            request.POST,
            instance=user_file,
            user=request.user,
        )
        if form.is_valid():
            form.save()
            messages.success(request, "File details updated.")
            return redirect("files")
        messages.error(request, "Please correct the errors below.")
    else:
        form = UserFileEditForm(instance=user_file, user=request.user)

    return render(
        request,
        "peerlearn/file_edit.html",
        {"form": form, "user_file": user_file},
    )


@login_required
@require_http_methods(["GET", "POST"])
def file_delete(request, pk):
    user_file = _get_manageable_user_file(request, pk)
    if request.method == "POST":
        stored_name = user_file.file.name
        storage = user_file.file.storage
        user_file.delete()
        if stored_name and not UserFile.objects.filter(file=stored_name).exists():
            try:
                storage.delete(stored_name)
            except OSError:
                messages.error(
                    request,
                    "The file record was deleted, but its physical file could not be removed.",
                )
                return redirect("files")
        messages.success(request, "File deleted.")
        return redirect("files")

    return render(
        request,
        "peerlearn/file_confirm_delete.html",
        {"user_file": user_file},
    )


# ---------------------------------------------------------------------------
# Sign up (login and logout use Django's built-in views, see urls.py)
# ---------------------------------------------------------------------------
def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()          # password is hashed automatically
            students, _ = Group.objects.get_or_create(name="Students")
            user.groups.add(students)
            login(request, user)        # log the new user in straight away
            messages.success(request, f"Welcome to PeerLearn, {user.username}!")
            return redirect("home")
    else:
        form = SignUpForm()
    return render(request, "peerlearn/signup.html", {"form": form})


# ---------------------------------------------------------------------------
# Login with a Student / Admin switch
# ---------------------------------------------------------------------------
class RoleLoginView(auth_views.LoginView):
    """Django's built-in login view, using our form with the Student / Admin switch."""

    template_name = "peerlearn/login.html"
    authentication_form = RoleAuthenticationForm

    def form_valid(self, form):
        # Remember which option was chosen; get_success_url() uses it.
        self.login_as = form.cleaned_data.get("login_as")
        return super().form_valid(form)

    def get_success_url(self):
        if getattr(self, "login_as", "") == "admin":
            return reverse("admin:index")      # the Django admin home page
        return super().get_success_url()       # student: ?next=... or the home page
