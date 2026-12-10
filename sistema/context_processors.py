"""Kintamieji, kurie automatiškai pasiekiami visuose HTML šablonuose."""
from .roles import get_profile, is_teacher


def role(request):
    if not request.user.is_authenticated:
        return {"is_teacher": False, "profile": None}
    return {"is_teacher": is_teacher(request.user), "profile": get_profile(request.user)}
