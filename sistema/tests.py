"""
Automatiniai testai. Paleidimas: python manage.py test

GitHub API testuose nekviečiamas: vietoj jo naudojami „netikri" (mock) atsakymai,
todėl testai veikia ir be interneto.
"""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import github
from .models import (AttendanceMark, Assessment, Course, Grade, Lecture, Note, Profile, Student,
                     weighted_average)
from .roles import is_teacher


def make_user(login, teacher=False):
    user = User.objects.create_user(username=login)
    Profile.objects.create(user=user, github_login=login,
                           role=Profile.TEACHER if teacher else Profile.STUDENT)
    return user


def fake_commit(sha, message, days_ago):
    date = (timezone.now() - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"sha": sha, "html_url": f"https://github.com/x/y/commit/{sha}",
            "commit": {"message": message, "author": {"name": "Jonas"}, "committer": {"date": date}}}


class UnitTests(TestCase):
    """Atskirų funkcijų testai."""

    def test_weighted_average(self):
        self.assertEqual(weighted_average([(10, 50), (6, 50)]), Decimal("8.00"))
        self.assertEqual(weighted_average([(10, 20), (5, 80)]), Decimal("6.00"))
        # Neįvertintos užduotys neskaičiuojamos
        self.assertEqual(weighted_average([(9, 20), (None, 80)]), Decimal("9.00"))
        self.assertIsNone(weighted_average([(None, 20)]))

    def test_parse_repo(self):
        self.assertEqual(github.parse_repo("https://github.com/jonas/projektas"), "jonas/projektas")
        self.assertEqual(github.parse_repo("https://github.com/jonas/projektas.git"), "jonas/projektas")
        self.assertEqual(github.parse_repo("github.com/jonas/projektas/tree/main/src"), "jonas/projektas")
        self.assertEqual(github.parse_repo("jonas/my.repo"), "jonas/my.repo")
        self.assertIsNone(github.parse_repo("ne nuoroda"))
        self.assertIsNone(github.parse_repo(""))

    def test_activity_status(self):
        teacher = make_user("dest", teacher=True)
        course = Course.objects.create(teacher=teacher, title="D")
        s = Student(course=course, full_name="A")
        self.assertEqual(s.activity()[0], "Nepateikta")
        s.repo_full_name = "a/b"
        s.repo_state = Student.REPO_OK
        for days, label in [(2, "Aktyvus"), (10, "Sulėtėjo"), (30, "Neaktyvus")]:
            s.last_commit_at = timezone.now() - timedelta(days=days)
            self.assertEqual(s.activity()[0], label)
        s.repo_state = Student.REPO_EMPTY
        self.assertEqual(s.activity()[0], "Tuščia repozitorija")

    def test_lithuanian_time_since(self):
        from .templatetags.laikas import pries
        now = timezone.now()
        self.assertEqual(pries(now - timedelta(seconds=20), now), "ką tik")
        self.assertEqual(pries(now - timedelta(minutes=5), now), "prieš 5 min.")
        self.assertEqual(pries(now - timedelta(hours=2, minutes=15), now), "prieš 2 val. 15 min.")
        self.assertEqual(pries(now - timedelta(days=3, minutes=10), now), "prieš 3 d.")
        self.assertEqual(pries(now - timedelta(days=9), now), "prieš 1 sav. 2 d.")
        self.assertEqual(pries(None), "")

    @override_settings(TEACHER_LOGINS=["destytoja"])
    def test_teacher_role_from_settings(self):
        from allauth.socialaccount.models import SocialAccount

        from .roles import update_profile_from_github

        user = User.objects.create_user(username="x")
        SocialAccount.objects.create(user=user, provider="github", uid="1",
                                     extra_data={"login": "Destytoja", "name": "Dėstytoja"})
        update_profile_from_github(user)
        self.assertTrue(is_teacher(user))
        other = User.objects.create_user(username="y")
        SocialAccount.objects.create(user=other, provider="github", uid="2", extra_data={"login": "studentas"})
        update_profile_from_github(other)
        self.assertFalse(is_teacher(other))


@override_settings(GITHUB_TOKEN="")
class FlowTests(TestCase):
    """Viso proceso testai: dėstytojas sukuria dalyką, studentas pateikia, dėstytojas vertina."""

    def setUp(self):
        self.teacher = make_user("destytojas", teacher=True)
        self.student_user = make_user("jonas")
        self.course = Course.objects.create(teacher=self.teacher, title="Python", group_name="PI23A")
        self.jonas = Student.objects.create(course=self.course, full_name="Jonas Jonaitis")
        self.l1 = Assessment.objects.create(course=self.course, title="L1", weight=40)
        self.l2 = Assessment.objects.create(course=self.course, title="L2", weight=60)

    def test_student_cannot_open_teacher_pages(self):
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse("journal", args=[self.course.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_teacher_sees_only_own_courses(self):
        other = make_user("kitas", teacher=True)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("journal", args=[self.course.pk])).status_code, 404)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(self.course.get_join_path())
        self.assertRedirects(response, f"/?next={self.course.get_join_path()}")

    def test_course_create_with_student_list(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("course_create"), {
            "title": "Java", "group_name": "PI23B", "semester": "", "description": "", "is_open": "on",
            "names": "Ona Onaitė\n\n  Petras   Petraitis \nOna Onaitė",
        })
        course = Course.objects.get(title="Java")
        self.assertRedirects(response, reverse("course_settings", args=[course.pk]))
        self.assertEqual(list(course.students.values_list("full_name", flat=True)),
                         ["Ona Onaitė", "Petras Petraitis"])

    def test_join_by_picking_name(self):
        self.client.force_login(self.student_user)
        page = self.client.get(self.course.get_join_path())
        self.assertContains(page, "Jonas Jonaitis")
        self.client.post(self.course.get_join_path(), {"student": self.jonas.pk})
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.user, self.student_user)
        # Antrą kartą atidarius nuorodą nukreipiama į dalyko puslapį
        response = self.client.get(self.course.get_join_path())
        self.assertRedirects(response, reverse("student_course", args=[self.course.pk]),
                             fetch_redirect_response=False)

    def test_join_not_in_list_needs_approval(self):
        self.client.force_login(self.student_user)
        self.client.post(self.course.get_join_path(), {"student": "new", "full_name": "Naujas Studentas"})
        student = Student.objects.get(full_name="Naujas Studentas")
        self.assertFalse(student.approved)
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(reverse("journal", args=[self.course.pk])), "Laukia patvirtinimo")
        self.client.post(reverse("student_detail", args=[self.course.pk, student.pk]), {"action": "approve"})
        student.refresh_from_db()
        self.assertTrue(student.approved)

    @mock.patch("sistema.github.get_commits")
    @mock.patch("sistema.github.get_repo")
    @mock.patch("sistema.github.list_user_repos", return_value=["jonas/projektas"])
    def test_submit_own_repo(self, _repos, get_repo, get_commits):
        get_repo.return_value = {"full_name": "jonas/projektas", "owner": {"login": "jonas"}}
        get_commits.return_value = [fake_commit("b" * 40, "Antras", 1), fake_commit("a" * 40, "Pirmas", 3)]
        self.jonas.user = self.student_user
        self.jonas.save()
        self.client.force_login(self.student_user)
        self.client.post(reverse("student_course", args=[self.course.pk]),
                         {"repo_url": "https://github.com/jonas/projektas"})
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.repo_full_name, "jonas/projektas")
        self.assertEqual(self.jonas.status, Student.SUBMITTED)
        self.assertEqual(self.jonas.commit_count, 2)
        self.assertEqual(self.jonas.last_commit_message, "Antras")
        self.assertEqual(self.jonas.activity()[0], "Aktyvus")

    @mock.patch("sistema.github.get_repo")
    @mock.patch("sistema.github.list_user_repos", return_value=[])
    def test_cannot_submit_someone_elses_repo(self, _repos, get_repo):
        get_repo.return_value = {"full_name": "kitas/projektas", "owner": {"login": "kitas"}}
        self.jonas.user = self.student_user
        self.jonas.save()
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("student_course", args=[self.course.pk]),
                                    {"repo_url": "kitas/projektas"}, follow=True)
        self.assertContains(response, "Pateikti galima tik savo repozitoriją")
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.repo_full_name, "")

    @mock.patch("sistema.github.get_repo")
    @mock.patch("sistema.github.list_user_repos", return_value=[])
    def test_private_repo_rejected(self, _repos, get_repo):
        get_repo.return_value = {"full_name": "jonas/slaptas", "owner": {"login": "jonas"}, "private": True}
        self.jonas.user = self.student_user
        self.jonas.save()
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("student_course", args=[self.course.pk]),
                                    {"repo_url": "jonas/slaptas"}, follow=True)
        self.assertContains(response, "privati")
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.repo_full_name, "")

    @mock.patch("sistema.github.get_repo", return_value=None)
    @mock.patch("sistema.github.list_user_repos", return_value=[])
    def test_missing_repo_rejected(self, _repos, _get_repo):
        self.jonas.user = self.student_user
        self.jonas.save()
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("student_course", args=[self.course.pk]),
                                    {"repo_url": "jonas/nera"}, follow=True)
        self.assertContains(response, "nerasta")

    def test_save_grades_and_average(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("journal", args=[self.course.pk]), {
            f"g-{self.jonas.pk}-{self.l1.pk}": "10",
            f"g-{self.jonas.pk}-{self.l2.pk}": "5,0",
        }, follow=True)
        self.assertContains(response, "Pažymiai išsaugoti")
        self.assertEqual(self.jonas.grade_average(), Decimal("7.00"))  # (10*40 + 5*60) / 100
        # Netinkamas pažymys neišsaugomas, tuščias langelis ištrina pažymį
        response = self.client.post(reverse("journal", args=[self.course.pk]), {
            f"g-{self.jonas.pk}-{self.l1.pk}": "11",
            f"g-{self.jonas.pk}-{self.l2.pk}": "",
        }, follow=True)
        self.assertContains(response, "Neišsaugoti netinkami pažymiai")
        self.assertEqual(Grade.objects.get(student=self.jonas, assessment=self.l1).value, Decimal("10"))
        self.assertFalse(Grade.objects.filter(student=self.jonas, assessment=self.l2).exists())

    def test_teacher_comment_and_resubmission(self):
        self.jonas.user = self.student_user
        self.jonas.repo_full_name = "jonas/projektas"
        self.jonas.status = Student.SUBMITTED
        self.jonas.save()
        self.client.force_login(self.teacher)
        self.client.post(reverse("student_detail", args=[self.course.pk, self.jonas.pk]),
                         {"action": "note", "text": "Trūksta README", "status": Student.NEEDS_CHANGES})
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.status, Student.NEEDS_CHANGES)
        # Studentas mato komentarą ir gali pateikti iš naujo net jei pateikimai uždaryti
        self.course.is_open = False
        self.course.save()
        self.client.force_login(self.student_user)
        with mock.patch("sistema.github.list_user_repos", return_value=[]):
            page = self.client.get(reverse("student_course", args=[self.course.pk]))
        self.assertContains(page, "Trūksta README")
        self.assertContains(page, "Pateikti iš naujo")
        with mock.patch("sistema.github.get_repo",
                        return_value={"full_name": "jonas/projektas", "owner": {"login": "jonas"}}), \
                mock.patch("sistema.github.get_commits", return_value=[]), \
                mock.patch("sistema.github.list_user_repos", return_value=[]):
            self.client.post(reverse("student_course", args=[self.course.pk]), {"repo_url": "jonas/projektas"})
        self.jonas.refresh_from_db()
        self.assertEqual(self.jonas.status, Student.SUBMITTED)
        self.assertTrue(Note.objects.filter(student=self.jonas, text__startswith="Pateikta iš naujo").exists())

    def test_attendance(self):
        petras = Student.objects.create(course=self.course, full_name="Petras")
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("attendance", args=[self.course.pk]),
                                    {"date": "2026-12-01", "topic": "Įvadas"})
        lecture = Lecture.objects.get(course=self.course)
        self.assertRedirects(response, reverse("lecture", args=[self.course.pk, lecture.pk]))
        self.client.post(reverse("lecture", args=[self.course.pk, lecture.pk]),
                         {"present": [self.jonas.pk], "topic": "Įvadas"})
        cancelled = Lecture.objects.create(course=self.course, cancelled=True)
        AttendanceMark.objects.create(lecture=cancelled, student=petras, present=False)
        self.assertEqual(self.jonas.attendance_percent(), 100)  # neįvykusi paskaita neskaičiuojama
        self.assertEqual(petras.attendance_percent(), 0)
        self.assertContains(self.client.get(reverse("attendance", args=[self.course.pk])), "100%")

    def test_csv_export(self):
        Grade.objects.create(student=self.jonas, assessment=self.l1, value=Decimal("8.5"))
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("export_csv", args=[self.course.pk]))
        content = response.content.decode("utf-8-sig")
        self.assertIn("Studentas;Repozitorija", content)
        self.assertIn("Jonas Jonaitis", content)
        self.assertIn("8,5", content)

    @mock.patch("sistema.github.sync_student")
    def test_sync_button(self, sync_student):
        self.jonas.repo_full_name = "jonas/projektas"
        self.jonas.save()
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("course_sync", args=[self.course.pk]), follow=True)
        self.assertContains(response, "Atnaujinta repozitorijų: 1")
        sync_student.assert_called_once()

    def test_empty_repo_sync(self):
        self.jonas.repo_full_name = "jonas/tuscia"
        self.jonas.save()
        with mock.patch("sistema.github.get_repo", return_value={"full_name": "jonas/tuscia"}), \
                mock.patch("sistema.github.get_commits", return_value=[]):
            github.sync_student(self.jonas)
        self.assertEqual(self.jonas.activity()[0], "Tuščia repozitorija")

    def test_expired_token_falls_back_to_public_access(self):
        """Pasenęs dėstytojo žetonas (401) neturi pažymėti repozitorijos kaip nepasiekiamos."""
        def fake_get(url, headers, params, timeout):
            response = mock.Mock()
            if "Authorization" in headers:
                response.status_code = 401
            elif url.endswith("/commits"):
                response.status_code, response.json.return_value = 200, [fake_commit("c" * 40, "Viešas", 1)]
            else:
                response.status_code, response.json.return_value = 200, {"full_name": "jonas/projektas"}
            return response

        self.jonas.repo_full_name = "jonas/projektas"
        self.jonas.save()
        with mock.patch("sistema.github.requests.get", side_effect=fake_get):
            github.sync_student(self.jonas, "pasenes-zetonas")
        self.assertEqual(self.jonas.repo_state, Student.REPO_OK)
        self.assertEqual(self.jonas.last_commit_message, "Viešas")

    def test_expired_token_and_private_repo_gives_clear_error(self):
        def fake_get(url, headers, params, timeout):
            return mock.Mock(status_code=401 if "Authorization" in headers else 404)

        self.jonas.repo_full_name = "jonas/slaptas"
        self.jonas.save()
        with mock.patch("sistema.github.requests.get", side_effect=fake_get):
            with self.assertRaisesMessage(github.GitHubError, "prieigos raktas negalioja"):
                github.sync_student(self.jonas, "pasenes-zetonas")
        self.jonas.refresh_from_db()
        self.assertNotEqual(self.jonas.repo_state, Student.REPO_MISSING)

    def test_all_pages_render(self):
        """Visi dėstytojo puslapiai atsidaro be klaidų."""
        self.client.force_login(self.teacher)
        lecture = Lecture.objects.create(course=self.course)
        for name, args in [("dashboard", []), ("course_create", []), ("journal", [self.course.pk]),
                           ("course_settings", [self.course.pk]), ("attendance", [self.course.pk]),
                           ("lecture", [self.course.pk, lecture.pk]),
                           ("student_detail", [self.course.pk, self.jonas.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
