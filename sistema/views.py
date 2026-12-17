"""
Puslapių logika (views).

Kiekviena funkcija gauna naršyklės užklausą (request) ir grąžina atsakymą:
HTML puslapį, nukreipimą į kitą puslapį arba CSV failą.
"""
import csv
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import github
from .forms import (AssessmentForm, CourseForm, LectureForm, NoteForm, StudentListForm,
                    SubmitRepoForm)
from .models import (AttendanceMark, Course, Grade, Note, Student, new_join_token,
                     weighted_average)
from .roles import get_profile, is_teacher, teacher_required


# ---------------------------------------------------------------------------
# Bendri puslapiai
# ---------------------------------------------------------------------------

def home(request):
    """Pradinis puslapis. Prisijungęs vartotojas nukreipiamas pagal vaidmenį."""
    if request.user.is_authenticated:
        return redirect("dashboard" if is_teacher(request.user) else "my_courses")
    return render(request, "sistema/home.html", {"next": request.GET.get("next", "")})


@login_required
def join(request, token):
    """
    Studentas atidarė dalyko nuorodą /j/<žetonas>/.
    Jis pasirenka savo vardą iš dėstytojo sąrašo arba įrašo savo vardą, jei sąraše jo nėra.
    """
    course = get_object_or_404(Course, join_token=token)
    existing = course.students.filter(user=request.user).first()
    if existing:
        return redirect("student_course", pk=course.pk)

    free_students = course.students.filter(user__isnull=True, approved=True)

    if request.method == "POST":
        choice = request.POST.get("student")
        if choice == "new":
            full_name = " ".join(request.POST.get("full_name", "").split())
            if not full_name:
                messages.error(request, "Įrašyk savo vardą ir pavardę.")
                return redirect("join", token=token)
            student = Student.objects.create(course=course, full_name=full_name, user=request.user, approved=False)
            Note.objects.create(student=student, kind=Note.EVENT,
                                text="Studentas prisijungė, jo nebuvo sąraše. Laukia dėstytojo patvirtinimo.")
        else:
            student = free_students.filter(pk=choice).first()
            if not student:
                messages.error(request, "Šis vardas jau užimtas arba neegzistuoja. Pasirink kitą.")
                return redirect("join", token=token)
            student.user = request.user
            student.save()
            Note.objects.create(student=student, kind=Note.EVENT,
                                text=f"Prisijungė GitHub paskyra {get_profile(request.user)}.")
        messages.success(request, f"Prisijungei prie dalyko „{course.title}“. Dabar pateik savo repozitoriją.")
        return redirect("student_course", pk=course.pk)

    return render(request, "sistema/join.html", {"course": course, "free_students": free_students})


# ---------------------------------------------------------------------------
# Studento puslapiai
# ---------------------------------------------------------------------------

@login_required
def my_courses(request):
    """Studento dalykų sąrašas."""
    enrollments = request.user.enrollments.select_related("course", "course__teacher")
    return render(request, "sistema/studentas/my_courses.html", {"enrollments": enrollments})


@login_required
def student_course(request, pk):
    """
    Studento dalyko puslapis: repozitorijos pateikimas, būsena, dėstytojo komentarai,
    pažymiai ir lankomumas.
    """
    student = get_object_or_404(Student.objects.select_related("course"), course_id=pk, user=request.user)
    course = student.course
    profile = get_profile(request.user)
    can_submit = course.is_open or student.status == Student.NEEDS_CHANGES

    repos = []
    if can_submit and profile.github_login:
        try:
            repos = github.list_user_repos(profile.github_login, github.user_token(request.user))
        except github.GitHubError:
            repos = []

    form = SubmitRepoForm(request.POST or None, repos=repos)
    if request.method == "POST":
        if not can_submit:
            messages.error(request, "Dėstytojas šiuo metu nepriima pateikimų.")
            return redirect("student_course", pk=pk)
        if form.is_valid():
            if submit_repo(request, student, form.cleaned_data["full_name"], profile):
                return redirect("student_course", pk=pk)

    grades = {g.assessment_id: g.value for g in student.grades.all()}
    assessments = [(a, grades.get(a.id)) for a in course.assessments.all()]
    return render(request, "sistema/studentas/course.html", {
        "course": course,
        "student": student,
        "form": form,
        "can_submit": can_submit,
        "assessments": assessments,
        "average": student.grade_average(),
        "attendance": student.attendance_percent(),
        "notes": student.notes.select_related("author"),
        "commits": student.commits.all()[:5],
    })


def submit_repo(request, student, full_name, profile):
    """
    Patikrina repozitoriją GitHub'e ir išsaugo pateikimą.
    Repozitorija turi egzistuoti, priklausyti pačiam studentui ir būti vieša.
    """
    try:
        repo = github.get_repo(full_name, github.user_token(request.user))
    except github.GitHubError as exc:
        messages.error(request, str(exc))
        return False
    if repo is None:
        messages.error(request, f"Repozitorija {full_name} nerasta. Patikrink nuorodą ir ar repozitorija vieša.")
        return False
    owner = repo["owner"]["login"]
    if profile.github_login and owner.lower() != profile.github_login.lower():
        messages.error(request, f"Repozitorija priklauso {owner}, o ne tau. Pateikti galima tik savo repozitoriją.")
        return False
    if repo.get("private"):
        # Dėstytojas privačios repozitorijos nematytų („Nepasiekiama“), todėl jos nepriimame.
        messages.error(request, f"Repozitorija {repo['full_name']} privati – padaryk ją viešą ir pateik iš naujo.")
        return False

    resubmission = student.status != Student.NOT_SUBMITTED
    student.repo_full_name = repo["full_name"]
    student.submitted_at = timezone.now()
    student.status = Student.SUBMITTED
    student.save()
    Note.objects.create(student=student, author=request.user, kind=Note.EVENT,
                        text=("Pateikta iš naujo: " if resubmission else "Pateikta repozitorija: ")
                        + student.repo_full_name)
    try:
        github.sync_student(student, github.user_token(request.user))
    except github.GitHubError:
        pass  # būseną dėstytojas galės atnaujinti vėliau
    messages.success(request, "Repozitorija pateikta. Dėstytojas ją mato savo žurnale.")
    return True


# ---------------------------------------------------------------------------
# Dėstytojo puslapiai
# ---------------------------------------------------------------------------

def teacher_course(request, pk):
    """Dėstytojas gali matyti tik savo dalykus."""
    return get_object_or_404(Course, pk=pk, teacher=request.user)


@teacher_required
def dashboard(request):
    courses = request.user.courses.all()
    return render(request, "sistema/destytojas/dashboard.html", {"courses": courses})


@teacher_required
def course_create(request):
    form = CourseForm(request.POST or None)
    list_form = StudentListForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and list_form.is_valid():
        with transaction.atomic():
            course = form.save(commit=False)
            course.teacher = request.user
            course.save()
            for name in list_form.cleaned_data["names"]:
                Student.objects.create(course=course, full_name=name)
        messages.success(request, "Dalykas sukurtas. Pridėk užduotis ir nusiųsk nuorodą studentams.")
        return redirect("course_settings", pk=course.pk)
    return render(request, "sistema/destytojas/course_form.html", {"form": form, "list_form": list_form})


def build_journal(course):
    """
    Paruošia žurnalo eilutes: kiekvienam studentui pažymiai pagal užduotis,
    svertinis vidurkis ir lankomumo procentas.
    """
    assessments = list(course.assessments.all())
    students = list(course.students.filter(approved=True))
    grades = {(g.student_id, g.assessment_id): g.value
              for g in Grade.objects.filter(assessment__course=course)}
    lectures = list(course.lectures.filter(cancelled=False))
    present = set(AttendanceMark.objects.filter(lecture__in=lectures, present=True)
                  .values_list("student_id", "lecture_id"))
    now = timezone.now()
    rows = []
    for s in students:
        values = [grades.get((s.id, a.id)) for a in assessments]
        attended = sum(1 for lec in lectures if (s.id, lec.id) in present)
        rows.append({
            "student": s,
            "activity": s.activity(now),
            "cells": list(zip(assessments, values)),
            "average": weighted_average(zip(values, [a.weight for a in assessments])),
            "attendance": round(attended * 100 / len(lectures)) if lectures else None,
        })
    return assessments, rows


@teacher_required
def journal(request, pk):
    """Vertinimo žurnalas: studentai, repozitorijos, pažymiai, vidurkiai, lankomumas."""
    course = teacher_course(request, pk)

    if request.method == "POST":
        errors = save_grades(request, course)
        if errors:
            messages.error(request, "Neišsaugoti netinkami pažymiai (turi būti 0–10): " + ", ".join(errors))
        else:
            messages.success(request, "Pažymiai išsaugoti.")
        return redirect("journal", pk=pk)

    assessments, rows = build_journal(course)
    return render(request, "sistema/destytojas/journal.html", {
        "course": course,
        "assessments": assessments,
        "rows": rows,
        "total_weight": sum(a.weight for a in assessments),
        "pending": course.students.filter(approved=False),
        "join_url": request.build_absolute_uri(course.get_join_path()),
    })


def save_grades(request, course):
    """
    Išsaugo visus žurnalo langelius. Langelio pavadinimas: g-<studento id>-<užduoties id>.
    Tuščias langelis ištrina pažymį. Grąžina klaidingų langelių sąrašą.
    """
    students = {s.id: s for s in course.students.all()}
    assessments = {a.id: a for a in course.assessments.all()}
    errors = []
    for key, raw in request.POST.items():
        if not key.startswith("g-"):
            continue
        try:
            _, sid, aid = key.split("-")
            student, assessment = students[int(sid)], assessments[int(aid)]
        except (ValueError, KeyError):
            continue
        raw = raw.strip().replace(",", ".")
        if raw == "":
            Grade.objects.filter(student=student, assessment=assessment).delete()
            continue
        try:
            value = Decimal(raw)
        except InvalidOperation:
            value = None
        if value is None or not (0 <= value <= 10):
            errors.append(f"{student.full_name} / {assessment.title}")
            continue
        Grade.objects.update_or_create(student=student, assessment=assessment, defaults={"value": value})
    return errors


@teacher_required
def course_settings(request, pk):
    """
    Dalyko nustatymai. Viename puslapyje kelios formos, jas atskiria laukas „action".
    """
    course = teacher_course(request, pk)
    action = request.POST.get("action") if request.method == "POST" else None

    course_form = CourseForm(request.POST if action == "course" else None, instance=course)
    list_form = StudentListForm(request.POST if action == "students" else None)
    assessment_form = AssessmentForm(request.POST if action == "assessment" else None)

    if action == "course" and course_form.is_valid():
        course_form.save()
        messages.success(request, "Dalyko informacija išsaugota.")
        return redirect("course_settings", pk=pk)
    if action == "students" and list_form.is_valid():
        existing = set(course.students.values_list("full_name", flat=True))
        added = 0
        for name in list_form.cleaned_data["names"]:
            if name not in existing:
                Student.objects.create(course=course, full_name=name)
                added += 1
        messages.success(request, f"Pridėta studentų: {added}.")
        return redirect("course_settings", pk=pk)
    if action == "assessment" and assessment_form.is_valid():
        assessment = assessment_form.save(commit=False)
        assessment.course = course
        assessment.position = course.assessments.count()
        assessment.save()
        messages.success(request, f"Užduotis „{assessment.title}“ pridėta.")
        return redirect("course_settings", pk=pk)
    if action == "delete_assessment":
        course.assessments.filter(pk=request.POST.get("assessment")).delete()
        messages.success(request, "Užduotis ir jos pažymiai ištrinti.")
        return redirect("course_settings", pk=pk)
    if action == "new_token":
        course.join_token = new_join_token()
        course.save()
        messages.success(request, "Sukurta nauja nuoroda. Senoji nebeveikia.")
        return redirect("course_settings", pk=pk)
    if action == "delete_course":
        if request.POST.get("confirm") == course.title:
            course.delete()
            messages.success(request, "Dalykas ištrintas.")
            return redirect("dashboard")
        messages.error(request, "Norėdamas ištrinti, tiksliai įrašyk dalyko pavadinimą.")
        return redirect("course_settings", pk=pk)

    assessments = course.assessments.all()
    return render(request, "sistema/destytojas/course_settings.html", {
        "course": course,
        "course_form": course_form,
        "list_form": list_form,
        "assessment_form": assessment_form,
        "assessments": assessments,
        "total_weight": sum(a.weight for a in assessments),
        "students": course.students.all(),
        "join_url": request.build_absolute_uri(course.get_join_path()),
    })


@teacher_required
def student_detail(request, pk, sid):
    """
    Vieno studento pateikimas: repozitorija, commit'ai, pastabos.
    Dėstytojas čia rašo komentarus, keičia būseną, patvirtina ar šalina studentą.
    """
    course = teacher_course(request, pk)
    student = get_object_or_404(Student, pk=sid, course=course)
    action = request.POST.get("action") if request.method == "POST" else None
    note_form = NoteForm(request.POST if action == "note" else None, initial={"status": student.status})

    if action == "note" and note_form.is_valid():
        text = note_form.cleaned_data["text"].strip()
        new_status = note_form.cleaned_data["status"]
        if new_status != student.status:
            student.status = new_status
            student.save()
            Note.objects.create(student=student, author=request.user, kind=Note.EVENT,
                                text=f"Būsena pakeista į „{student.get_status_display()}“.")
        if text:
            Note.objects.create(student=student, author=request.user, text=text)
        messages.success(request, "Išsaugota. Studentas mato komentarą savo puslapyje.")
        return redirect("student_detail", pk=pk, sid=sid)
    if action == "approve":
        student.approved = True
        student.save()
        messages.success(request, f"{student.full_name} patvirtintas.")
        return redirect("journal", pk=pk)
    if action == "rename":
        name = " ".join(request.POST.get("full_name", "").split())
        if name:
            student.full_name = name
            student.save()
            messages.success(request, "Vardas pakeistas.")
        return redirect("student_detail", pk=pk, sid=sid)
    if action == "unlink":
        student.user = None
        student.save()
        messages.success(request, "GitHub paskyra atsieta. Studentas gali vėl pasirinkti savo vardą.")
        return redirect("student_detail", pk=pk, sid=sid)
    if action == "sync":
        try:
            github.sync_student(student, github.user_token(request.user))
            messages.success(request, "Repozitorijos informacija atnaujinta.")
        except github.GitHubError as exc:
            messages.error(request, str(exc))
        return redirect("student_detail", pk=pk, sid=sid)
    if action == "delete":
        student.delete()
        messages.success(request, "Studentas pašalintas iš dalyko.")
        return redirect("journal", pk=pk)

    grades = {g.assessment_id: g.value for g in student.grades.all()}
    return render(request, "sistema/destytojas/student_detail.html", {
        "course": course,
        "student": student,
        "activity": student.activity(),
        "note_form": note_form,
        "notes": student.notes.select_related("author"),
        "commits": student.commits.all()[:20],
        "assessments": [(a, grades.get(a.id)) for a in course.assessments.all()],
        "average": student.grade_average(),
        "attendance": student.attendance_percent(),
    })


@teacher_required
@require_POST
def course_sync(request, pk):
    """Mygtukas „Atnaujinti iš GitHub": parsiunčia visų studentų commit'us."""
    course = teacher_course(request, pk)
    ok, failed = github.sync_course(course)
    if failed:
        messages.warning(request, f"Atnaujinta: {ok}, nepavyko: {failed}. Pabandyk vėliau.")
    else:
        messages.success(request, f"Atnaujinta repozitorijų: {ok}.")
    return redirect("journal", pk=pk)


@teacher_required
def export_csv(request, pk):
    """Žurnalo eksportas į CSV failą (atsidaro Excel'yje)."""
    course = teacher_course(request, pk)
    assessments, rows = build_journal(course)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="zurnalas-{course.pk}.csv"'
    response.write("﻿")  # kad Excel teisingai rodytų lietuviškas raides
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Studentas", "Repozitorija", "Būsena", "Aktyvumas", "Paskutinis commit'as"]
                    + [f"{a.title} ({a.weight}%)" for a in assessments]
                    + ["Vidurkis", "Lankomumas %"])
    for row in rows:
        s = row["student"]
        writer.writerow(
            [s.full_name, s.repo_url, s.get_status_display(), row["activity"][0],
             timezone.localtime(s.last_commit_at).strftime("%Y-%m-%d %H:%M") if s.last_commit_at else ""]
            + [str(v).replace(".", ",") if v is not None else "" for _, v in row["cells"]]
            + [str(row["average"]).replace(".", ",") if row["average"] is not None else "",
               row["attendance"] if row["attendance"] is not None else ""]
        )
    return response


# ---------------------------------------------------------------------------
# Lankomumas
# ---------------------------------------------------------------------------

@teacher_required
def attendance(request, pk):
    """Paskaitų sąrašas, naujos paskaitos kūrimas ir viso semestro lankomumo suvestinė."""
    course = teacher_course(request, pk)
    form = LectureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        lecture = form.save(commit=False)
        lecture.course = course
        lecture.save()
        return redirect("lecture", pk=pk, lid=lecture.pk)

    lectures = list(course.lectures.all())
    students = list(course.students.filter(approved=True))
    present = set(AttendanceMark.objects.filter(lecture__course=course, present=True)
                  .values_list("student_id", "lecture_id"))
    held = [lec for lec in lectures if not lec.cancelled]
    rows = []
    for s in students:
        cells = [(lec, (s.id, lec.id) in present) for lec in lectures]
        attended = sum(1 for lec in held if (s.id, lec.id) in present)
        rows.append({"student": s, "cells": cells,
                     "percent": round(attended * 100 / len(held)) if held else None})
    return render(request, "sistema/destytojas/attendance.html", {
        "course": course, "form": form, "lectures": lectures, "rows": rows,
    })


@teacher_required
def lecture(request, pk, lid):
    """Vienos paskaitos lankomumo žymėjimas varnelėmis."""
    course = teacher_course(request, pk)
    lec = get_object_or_404(course.lectures, pk=lid)
    students = course.students.filter(approved=True)

    if request.method == "POST":
        if request.POST.get("action") == "delete":
            lec.delete()
            messages.success(request, "Paskaita ištrinta.")
            return redirect("attendance", pk=pk)
        present_ids = {int(x) for x in request.POST.getlist("present") if x.isdigit()}
        lec.cancelled = bool(request.POST.get("cancelled"))
        lec.topic = request.POST.get("topic", lec.topic)
        lec.save()
        for s in students:
            AttendanceMark.objects.update_or_create(lecture=lec, student=s,
                                                    defaults={"present": s.id in present_ids})
        messages.success(request, "Lankomumas išsaugotas.")
        return redirect("attendance", pk=pk)

    present = set(lec.marks.filter(present=True).values_list("student_id", flat=True))
    return render(request, "sistema/destytojas/lecture.html", {
        "course": course, "lecture": lec,
        "students": [(s, s.id in present) for s in students],
    })
