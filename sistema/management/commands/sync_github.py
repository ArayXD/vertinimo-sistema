"""
Komanda: python manage.py sync_github
Atnaujina visų dalykų studentų repozitorijas iš GitHub.
Serveryje ją galima paleisti automatiškai, pvz. kas 30 min (cron).
"""
from django.core.management.base import BaseCommand

from sistema.github import sync_course
from sistema.models import Course


class Command(BaseCommand):
    help = "Atnaujina studentų repozitorijų commit'us iš GitHub"

    def handle(self, *args, **options):
        for course in Course.objects.filter(is_open=True):
            ok, failed = sync_course(course)
            self.stdout.write(f"{course}: atnaujinta {ok}, nepavyko {failed}")
