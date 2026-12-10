"""Django administravimo puslapis (/admin/): galima peržiūrėti ir taisyti visas lenteles."""
from django.contrib import admin

from . import models


@admin.register(models.Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "github_login", "name", "role")
    list_filter = ("role",)
    list_editable = ("role",)


class StudentInline(admin.TabularInline):
    model = models.Student
    fields = ("full_name", "user", "approved", "repo_full_name", "status")
    extra = 0


class AssessmentInline(admin.TabularInline):
    model = models.Assessment
    extra = 0


@admin.register(models.Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "group_name", "semester", "teacher", "is_open")
    inlines = [AssessmentInline, StudentInline]


@admin.register(models.Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "course", "user", "repo_full_name", "status", "last_commit_at")
    list_filter = ("course", "status")
    search_fields = ("full_name", "repo_full_name")


admin.site.register([models.Assessment, models.Grade, models.Lecture, models.AttendanceMark,
                     models.Commit, models.Note])
