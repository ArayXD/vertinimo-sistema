"""Puslapių adresai: kuris URL atidaro kurią funkciją iš views.py."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("j/<str:token>/", views.join, name="join"),
    # Studentas
    path("mano/", views.my_courses, name="my_courses"),
    path("mano/<int:pk>/", views.student_course, name="student_course"),
    # Dėstytojas
    path("destytojas/", views.dashboard, name="dashboard"),
    path("dalykai/naujas/", views.course_create, name="course_create"),
    path("dalykai/<int:pk>/", views.journal, name="journal"),
    path("dalykai/<int:pk>/nustatymai/", views.course_settings, name="course_settings"),
    path("dalykai/<int:pk>/studentai/<int:sid>/", views.student_detail, name="student_detail"),
    path("dalykai/<int:pk>/atnaujinti/", views.course_sync, name="course_sync"),
    path("dalykai/<int:pk>/csv/", views.export_csv, name="export_csv"),
    path("dalykai/<int:pk>/lankomumas/", views.attendance, name="attendance"),
    path("dalykai/<int:pk>/lankomumas/<int:lid>/", views.lecture, name="lecture"),
]
