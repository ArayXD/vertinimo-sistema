"""Formos: ką vartotojas įveda puslapiuose ir kaip tai patikrinama."""
from django import forms

from . import github
from .models import Assessment, Course, Lecture, Student


class BootstrapMixin:
    """Prideda Bootstrap CSS klases visiems formos laukams, kad jie gražiai atrodytų."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = (widget.attrs.get("class", "") + " " + css).strip()


def parse_names(text):
    """Studentų sąrašą (po vieną eilutėje) paverčia vardų sąrašu be tuščių eilučių ir pasikartojimų."""
    names = []
    for line in (text or "").splitlines():
        name = " ".join(line.split())
        if name and name not in names:
            names.append(name)
    return names


class CourseForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "group_name", "semester", "description", "is_open"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class StudentListForm(BootstrapMixin, forms.Form):
    names = forms.CharField(
        label="Studentų sąrašas",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "Vardenis Pavardenis\nJonas Jonaitis"}),
        help_text="Po vieną studentą eilutėje. Galima nukopijuoti iš Excel ar Moodle.",
    )

    def clean_names(self):
        return parse_names(self.cleaned_data["names"])


class AssessmentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ["title", "weight", "due_date", "description"]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 2}),
        }


class LectureForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Lecture
        fields = ["date", "topic"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}


class SubmitRepoForm(BootstrapMixin, forms.Form):
    """Studentas pasirenka repozitoriją iš sąrašo arba įklijuoja nuorodą."""

    repo_choice = forms.ChoiceField(label="Pasirink iš savo repozitorijų", required=False)
    repo_url = forms.CharField(label="arba įklijuok nuorodą", required=False,
                               widget=forms.TextInput(attrs={"placeholder": "https://github.com/vardas/projektas"}))

    def __init__(self, *args, repos=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["repo_choice"].choices = [("", "— pasirink —")] + [(r, r) for r in repos]

    def clean(self):
        data = super().clean()
        text = data.get("repo_url") or data.get("repo_choice")
        if not text:
            raise forms.ValidationError("Pasirink repozitoriją arba įklijuok jos nuorodą.")
        full_name = github.parse_repo(text)
        if not full_name:
            raise forms.ValidationError("Neatpažinta nuoroda. Pavyzdys: https://github.com/vardas/projektas")
        data["full_name"] = full_name
        return data


class NoteForm(BootstrapMixin, forms.Form):
    """Dėstytojo komentaras prie pateikimo ir (nebūtinai) naujos būsenos nustatymas."""

    text = forms.CharField(label="Komentaras studentui", required=False,
                           widget=forms.Textarea(attrs={"rows": 3}))
    status = forms.ChoiceField(label="Pateikimo būsena", choices=Student.STATUS_CHOICES)
