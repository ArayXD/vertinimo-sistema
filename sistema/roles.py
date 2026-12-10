"""
Vaidmenys: dėstytojas ir studentas.

Dėstytojas yra vartotojas, kurio GitHub vardas įrašytas nustatyme TEACHER_LOGINS
(arba kuriam vaidmuo pakeistas administravimo puslapyje). Visi kiti yra studentai.
"""
from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import Profile


def get_profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


def update_profile_from_github(user):
    """Po prisijungimo nukopijuoja GitHub duomenis į profilį ir nustato vaidmenį."""
    from allauth.socialaccount.models import SocialAccount

    profile = get_profile(user)
    account = SocialAccount.objects.filter(user=user, provider="github").first()
    if account:
        data = account.extra_data or {}
        profile.github_login = data.get("login", "") or profile.github_login
        profile.name = data.get("name") or profile.name
        profile.avatar_url = data.get("avatar_url") or profile.avatar_url
    if profile.github_login.lower() in settings.TEACHER_LOGINS:
        profile.role = Profile.TEACHER
    profile.save()
    return profile


def is_teacher(user):
    if not user.is_authenticated:
        return False
    return user.is_superuser or get_profile(user).is_teacher


def teacher_required(view):
    """Dekoratorius: puslapį gali atidaryti tik dėstytojas."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_teacher(request.user):
            raise PermissionDenied("Šis puslapis skirtas tik dėstytojams.")
        return view(request, *args, **kwargs)

    return wrapper
