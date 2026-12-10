"""
Duomenų modelis (duomenų bazės lentelės).

Kiekviena klasė čia yra viena lentelė SQLite duomenų bazėje.
Ryšiai:
  Dėstytojas (User) 1 -> N Dalykas (Course)
  Dalykas 1 -> N Studentas (Student), Užduotis (Assessment), Paskaita (Lecture)
  Studentas + Užduotis -> Pažymys (Grade)
  Studentas + Paskaita -> Lankomumo žymė (AttendanceMark)
  Studentas 1 -> N Commit, Pastaba (Note)
"""
import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


def new_join_token():
    """Atsitiktinis, sunkiai atspėjamas žetonas dalyko pateikimo nuorodai."""
    return secrets.token_urlsafe(9)


def weighted_average(pairs):
    """
    Svertinis vidurkis iš porų (pažymys, svoris).
    Skaičiuojamas tik iš jau įvertintų užduočių: sum(pažymys * svoris) / sum(svoris).
    Grąžina None, jei nėra nė vieno pažymio.
    """
    graded = [(Decimal(v), Decimal(w)) for v, w in pairs if v is not None and w]
    total_weight = sum(w for _, w in graded)
    if not total_weight:
        return None
    return round(sum(v * w for v, w in graded) / total_weight, 2)


class Profile(models.Model):
    """Papildoma informacija apie vartotoją: GitHub vardas ir vaidmuo."""

    TEACHER = "teacher"
    STUDENT = "student"
    ROLE_CHOICES = [(TEACHER, "Dėstytojas"), (STUDENT, "Studentas")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    github_login = models.CharField("GitHub vardas", max_length=100, blank=True)
    name = models.CharField("Vardas", max_length=200, blank=True)
    avatar_url = models.URLField("Nuotrauka", blank=True)
    role = models.CharField("Vaidmuo", max_length=10, choices=ROLE_CHOICES, default=STUDENT)

    class Meta:
        verbose_name = "Profilis"
        verbose_name_plural = "Profiliai"

    def __str__(self):
        return self.github_login or self.user.username

    @property
    def is_teacher(self):
        return self.role == self.TEACHER


class Course(models.Model):
    """Dalykas (pvz. „Programavimas su Python", grupė PI23A)."""

    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="courses",
                                verbose_name="Dėstytojas")
    title = models.CharField("Dalyko pavadinimas", max_length=200)
    group_name = models.CharField("Grupė", max_length=50, blank=True)
    semester = models.CharField("Semestras", max_length=50, blank=True, help_text="Pvz. 2026 ruduo")
    description = models.TextField("Aprašymas studentams", blank=True)
    join_token = models.CharField("Nuorodos žetonas", max_length=32, unique=True, default=new_join_token)
    is_open = models.BooleanField("Priimami pateikimai", default=True)
    created_at = models.DateTimeField("Sukurta", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Dalykas"
        verbose_name_plural = "Dalykai"

    def __str__(self):
        return f"{self.title} ({self.group_name})" if self.group_name else self.title

    def get_join_path(self):
        return reverse("join", args=[self.join_token])


class Student(models.Model):
    """
    Viena eilutė dalyko studentų sąraše.
    Studentas (sąrašo eilutė) nėra tas pats kaip vartotojas (GitHub paskyra):
    kai studentas atidaro nuorodą ir pasirenka savo vardą, eilutė susiejama su paskyra (user).
    Vienam dalykui studentas pateikia vieną repozitoriją.
    """

    # Pateikimo būsenos
    NOT_SUBMITTED = "nepateikta"
    SUBMITTED = "pateikta"
    NEEDS_CHANGES = "taisyti"
    ACCEPTED = "priimta"
    STATUS_CHOICES = [
        (NOT_SUBMITTED, "Nepateikta"),
        (SUBMITTED, "Pateikta"),
        (NEEDS_CHANGES, "Reikia pataisyti"),
        (ACCEPTED, "Priimta"),
    ]

    # Repozitorijos būsena po paskutinio tikrinimo GitHub'e
    REPO_OK = "ok"
    REPO_EMPTY = "tuscia"
    REPO_MISSING = "nepasiekiama"

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="students", verbose_name="Dalykas")
    full_name = models.CharField("Vardas, pavardė", max_length=200)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="enrollments", verbose_name="GitHub paskyra")
    approved = models.BooleanField("Patvirtintas", default=True,
                                   help_text="Studentai, kurių nebuvo sąraše, laukia dėstytojo patvirtinimo")

    repo_full_name = models.CharField("Repozitorija", max_length=200, blank=True, help_text="savininkas/pavadinimas")
    submitted_at = models.DateTimeField("Pateikta", null=True, blank=True)
    status = models.CharField("Būsena", max_length=20, choices=STATUS_CHOICES, default=NOT_SUBMITTED)

    repo_state = models.CharField("Repozitorijos būsena", max_length=20, blank=True)
    last_commit_sha = models.CharField(max_length=40, blank=True)
    last_commit_message = models.CharField("Paskutinis commit'as", max_length=300, blank=True)
    last_commit_at = models.DateTimeField("Paskutinio commit'o laikas", null=True, blank=True)
    commit_count = models.PositiveIntegerField("Commit'ų skaičius", default=0)
    last_synced_at = models.DateTimeField("Tikrinta GitHub'e", null=True, blank=True)

    class Meta:
        ordering = ["full_name"]
        verbose_name = "Studentas"
        verbose_name_plural = "Studentai"
        constraints = [
            # Vienas vartotojas dalyke gali būti tik vieną kartą
            models.UniqueConstraint(fields=["course", "user"], name="unique_student_per_course",
                                    condition=models.Q(user__isnull=False)),
        ]

    def __str__(self):
        return self.full_name

    @property
    def repo_url(self):
        return f"https://github.com/{self.repo_full_name}" if self.repo_full_name else ""

    def activity(self, now=None):
        """
        Aktyvumo būsena pagal paskutinio commit'o datą.
        Grąžina (tekstas, Bootstrap spalva).
        """
        now = now or timezone.now()
        if not self.repo_full_name:
            return ("Nepateikta", "secondary")
        if self.repo_state == self.REPO_MISSING:
            return ("Nepasiekiama", "dark")
        if self.repo_state == self.REPO_EMPTY:
            return ("Tuščia repozitorija", "secondary")
        if not self.last_commit_at:
            return ("Dar netikrinta", "light")
        days = (now - self.last_commit_at).days
        if days <= 7:
            return ("Aktyvus", "success")
        if days <= 14:
            return ("Sulėtėjo", "warning")
        return ("Neaktyvus", "danger")

    def status_color(self):
        return {
            self.NOT_SUBMITTED: "secondary",
            self.SUBMITTED: "primary",
            self.NEEDS_CHANGES: "warning",
            self.ACCEPTED: "success",
        }.get(self.status, "secondary")

    def grade_average(self):
        """Svertinis visų šio studento pažymių vidurkis."""
        return weighted_average((g.value, g.assessment.weight) for g in self.grades.select_related("assessment"))

    def attendance_percent(self):
        """Kiek procentų įvykusių paskaitų studentas lankė."""
        lectures = self.course.lectures.filter(cancelled=False)
        total = lectures.count()
        if not total:
            return None
        present = self.attendance_marks.filter(present=True, lecture__in=lectures).count()
        return round(present * 100 / total)


class Assessment(models.Model):
    """Užduotis / žurnalo stulpelis (pvz. L1, L2, Kolokviumas) su svoriu procentais."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="assessments")
    title = models.CharField("Pavadinimas", max_length=100)
    weight = models.PositiveIntegerField("Svoris, %", default=10, validators=[MaxValueValidator(100)])
    due_date = models.DateField("Terminas", null=True, blank=True)
    description = models.TextField("Aprašymas", blank=True)
    position = models.PositiveIntegerField("Eilė", default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "Užduotis"
        verbose_name_plural = "Užduotys"

    def __str__(self):
        return f"{self.title} ({self.weight}%)"


class Grade(models.Model):
    """Vienas pažymys (žurnalo langelis)."""

    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="grades")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="grades")
    value = models.DecimalField("Pažymys", max_digits=3, decimal_places=1,
                                validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("10"))])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("assessment", "student")]
        verbose_name = "Pažymys"
        verbose_name_plural = "Pažymiai"

    def __str__(self):
        return f"{self.student} {self.assessment.title}: {self.value}"


class Lecture(models.Model):
    """Viena paskaita lankomumui žymėti."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lectures")
    date = models.DateField("Data", default=timezone.localdate)
    topic = models.CharField("Tema", max_length=200, blank=True)
    cancelled = models.BooleanField("Neįvyko", default=False)

    class Meta:
        ordering = ["date", "id"]
        verbose_name = "Paskaita"
        verbose_name_plural = "Paskaitos"

    def __str__(self):
        return f"{self.date} {self.topic}".strip()


class AttendanceMark(models.Model):
    """Ar studentas buvo paskaitoje."""

    lecture = models.ForeignKey(Lecture, on_delete=models.CASCADE, related_name="marks")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_marks")
    present = models.BooleanField("Dalyvavo", default=False)

    class Meta:
        unique_together = [("lecture", "student")]
        verbose_name = "Lankomumo žymė"
        verbose_name_plural = "Lankomumo žymės"


class Commit(models.Model):
    """Studento repozitorijos commit'as, parsiųstas iš GitHub API."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="commits")
    sha = models.CharField(max_length=40)
    message = models.CharField("Žinutė", max_length=300)
    author = models.CharField("Autorius", max_length=200, blank=True)
    committed_at = models.DateTimeField("Laikas")
    url = models.URLField(blank=True)
    seen_at = models.DateTimeField("Pirmą kartą pamatyta", auto_now_add=True,
                                   help_text="Kada sistema pamatė commit'ą (datos commit'e galima suklastoti)")

    class Meta:
        ordering = ["-committed_at"]
        unique_together = [("student", "sha")]
        verbose_name = "Commit'as"
        verbose_name_plural = "Commit'ai"

    def __str__(self):
        return f"{self.sha[:7]} {self.message}"


class Note(models.Model):
    """
    Pastaba prie pateikimo: dėstytojo komentaras arba sistemos įvykis
    (pvz. „Pateikta repozitorija ..."). Studentas mato visas savo pastabas.
    """

    COMMENT = "comment"
    EVENT = "event"
    KIND_CHOICES = [(COMMENT, "Komentaras"), (EVENT, "Įvykis")]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=COMMENT)
    text = models.TextField("Tekstas")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "Pastaba"
        verbose_name_plural = "Pastabos"

    def __str__(self):
        return self.text[:50]
