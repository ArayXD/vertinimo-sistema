"""
Darbas su GitHub REST API (https://docs.github.com/en/rest).

Naudojami tik trys GitHub adresai:
  GET /users/{login}/repos          studento viešų repozitorijų sąrašas
  GET /repos/{owner}/{repo}         ar repozitorija egzistuoja ir kam priklauso
  GET /repos/{owner}/{repo}/commits paskutiniai commit'ai
"""
import re
from datetime import datetime

import requests
from django.conf import settings
from django.utils import timezone

API_URL = "https://api.github.com"
TIMEOUT = 10  # sekundės

# Leidžiami formatai: "owner/repo", "https://github.com/owner/repo", "...repo.git", "...repo/tree/main"
_REPO_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:github\.com/)?"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<name>[A-Za-z0-9._-]+?)"
    r"(?:\.git)?(?:/.*)?$"
)


class GitHubError(Exception):
    """GitHub nepasiekiamas arba viršytas užklausų limitas."""


def parse_repo(text):
    """Iš nuorodos ar „owner/repo" teksto grąžina „owner/repo" arba None."""
    text = (text or "").strip().rstrip("/")
    match = _REPO_RE.match(text)
    if not match:
        return None
    return f"{match['owner']}/{match['name']}"


def _get(path, token=None, params=None):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(API_URL + path, headers=headers, params=params, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise GitHubError(f"Nepavyko susisiekti su GitHub: {exc}") from exc
    if response.status_code == 401 and token:
        # Išsaugotas žetonas nebegalioja. Viešas repozitorijas galima pasiekti ir be jo,
        # todėl bandome dar kartą be žetono.
        response = _get(path, None, params)
        if response.status_code != 200:
            raise GitHubError("GitHub prieigos raktas negalioja – atsijunk ir vėl prisijunk per GitHub.")
        return response
    if response.status_code in (403, 429):
        raise GitHubError("GitHub laikinai riboja užklausas. Pabandykite po kelių minučių.")
    return response


def user_token(user):
    """Vartotojo GitHub žetonas, kurį django-allauth išsaugojo prisijungimo metu."""
    from allauth.socialaccount.models import SocialToken

    token = SocialToken.objects.filter(account__user=user, account__provider="github").first()
    return token.token if token else None


def list_user_repos(login, token=None):
    """Studento viešos repozitorijos, naujausiai atnaujintos pirmos."""
    response = _get(f"/users/{login}/repos", token, {"sort": "pushed", "per_page": 100})
    if response.status_code != 200:
        return []
    return [r["full_name"] for r in response.json() if not r.get("fork")]


def get_repo(full_name, token=None):
    """Repozitorijos informacija (dict) arba None, jei nerasta / privati (404)."""
    response = _get(f"/repos/{full_name}", token)
    if response.status_code == 200:
        return response.json()
    if response.status_code == 404:
        return None
    raise GitHubError(f"GitHub atsakė klaida {response.status_code}")


def get_commits(full_name, token=None, per_page=30):
    """Paskutiniai commit'ai. Tuščia repozitorija grąžina []."""
    response = _get(f"/repos/{full_name}/commits", token, {"per_page": per_page})
    if response.status_code == 409:  # GitHub: „Git Repository is empty"
        return []
    if response.status_code != 200:
        raise GitHubError(f"GitHub atsakė klaida {response.status_code}")
    return response.json()


def _parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def sync_student(student, token=None):
    """
    Atnaujina vieno studento repozitorijos būseną ir commit'us duomenų bazėje.
    """
    from .models import Commit, Student

    if not student.repo_full_name:
        return
    repo = get_repo(student.repo_full_name, token)
    if repo is None:
        student.repo_state = Student.REPO_MISSING
    else:
        commits = get_commits(student.repo_full_name, token)
        if not commits:
            student.repo_state = Student.REPO_EMPTY
            student.last_commit_sha = ""
            student.last_commit_message = ""
            student.last_commit_at = None
        else:
            student.repo_state = Student.REPO_OK
            for item in commits:
                info = item["commit"]
                Commit.objects.get_or_create(
                    student=student,
                    sha=item["sha"],
                    defaults={
                        "message": info["message"].splitlines()[0][:300] if info["message"] else "",
                        "author": (info.get("author") or {}).get("name", "")[:200],
                        "committed_at": _parse_time(info["committer"]["date"]),
                        "url": item.get("html_url", ""),
                    },
                )
            newest = student.commits.first()
            student.last_commit_sha = newest.sha
            student.last_commit_message = newest.message
            student.last_commit_at = newest.committed_at
        student.commit_count = student.commits.count()
    student.last_synced_at = timezone.now()
    student.save()


def sync_course(course):
    """
    Atnaujina visų dalyko studentų repozitorijas.
    Grąžina (pavyko, nepavyko) skaičius.
    """
    token = settings.GITHUB_TOKEN or user_token(course.teacher)
    ok = failed = 0
    for student in course.students.exclude(repo_full_name=""):
        try:
            sync_student(student, token)
            ok += 1
        except GitHubError:
            failed += 1
    return ok, failed
