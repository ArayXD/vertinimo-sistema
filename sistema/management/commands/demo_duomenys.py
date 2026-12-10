"""
Komanda: python manage.py demo_duomenys
Sukuria demonstracinį dalyką su studentais, užduotimis, pažymiais ir lankomumu,
kad programą būtų galima išbandyti be tikrų studentų.
Prisijungti galima per /admin/ su vartotoju „destytojas" / slaptažodžiu „demo12345".
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from sistema.models import (Assessment, AttendanceMark, Course, Grade, Lecture, Note, Profile,
                            Student)

STUDENTS = [
    ("Jonas Jonaitis", "octocat/Hello-World"),
    ("Ona Onaitė", "octocat/Spoon-Knife"),
    ("Petras Petraitis", "octocat/linguist"),
    ("Greta Gretaitė", ""),
    ("Lukas Lukaitis", ""),
]


class Command(BaseCommand):
    help = "Sukuria demonstracinius duomenis"

    def handle(self, *args, **options):
        random.seed(1)
        teacher, created = User.objects.get_or_create(username="destytojas", defaults={"is_staff": True,
                                                                                         "is_superuser": True})
        if created:
            teacher.set_password("demo12345")
            teacher.save()
        Profile.objects.update_or_create(user=teacher, defaults={"role": Profile.TEACHER, "name": "Demo Dėstytojas"})

        course = Course.objects.create(teacher=teacher, title="Programavimas su Python (demo)",
                                       group_name="PI23A", semester="2026 ruduo",
                                       description="Pateik savo projekto repozitoriją. Užduotys L1–L3 ir kolokviumas.")
        assessments = [Assessment.objects.create(course=course, title=t, weight=w, position=i)
                       for i, (t, w) in enumerate([("L1", 20), ("L2", 20), ("L3", 20), ("Kolokviumas", 40)])]
        today = timezone.localdate()
        lectures = [Lecture.objects.create(course=course, date=today - timedelta(days=7 * i), topic=f"Tema {i}")
                    for i in range(5, 0, -1)]
        for name, repo in STUDENTS:
            student = Student.objects.create(course=course, full_name=name, repo_full_name=repo,
                                             status=Student.SUBMITTED if repo else Student.NOT_SUBMITTED,
                                             submitted_at=timezone.now() if repo else None)
            if repo:
                Note.objects.create(student=student, kind=Note.EVENT, text=f"Pateikta repozitorija: {repo}")
            for a in assessments[:2]:
                Grade.objects.create(student=student, assessment=a, value=Decimal(random.randint(5, 10)))
            for lec in lectures:
                AttendanceMark.objects.create(lecture=lec, student=student, present=random.random() > 0.25)

        self.stdout.write(self.style.SUCCESS(
            f"Sukurta: {course}. Prisijunk /admin/ (destytojas / demo12345), tada atidaryk /dalykai/{course.pk}/"))
