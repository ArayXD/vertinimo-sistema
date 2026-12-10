# Programavimo darbų pateikimo ir vertinimo sistema

Bakalauro darbas, Vilniaus kolegija, Elektronikos ir informatikos fakultetas.

Paprasta „GitHub Classroom" alternatyva: dėstytojas sukuria dalyką ir gauna nuorodą,
studentai per ją prisijungia su GitHub ir pateikia savo repozitoriją, o dėstytojas vienoje vietoje
mato pateikimus, commit'ų aktyvumą, rašo pažymius, komentarus ir žymi lankomumą.

**Technologijos:** Python 3.12+, Django 5.2, django-allauth (GitHub OAuth), SQLite, Bootstrap 5, GitHub REST API.

## Paleidimas savo kompiuteryje (Windows)

Reikia: [Python 3.12 ar naujesnio](https://www.python.org/downloads/) (diegiant pažymėk „Add Python to PATH") ir Git.

```powershell
git clone https://github.com/ArayXD/vertinimo-sistema.git
cd vertinimo-sistema
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # ir įrašyk GitHub raktus, žr. docs/github-oauth.md
python manage.py migrate
python manage.py runserver
```

Atidaryk **http://127.0.0.1:8000**.

macOS / Linux: vietoj `.venv\Scripts\activate` rašyk `source .venv/bin/activate`, vietoj `copy` rašyk `cp`.

### Išbandyti be GitHub raktų

```powershell
python manage.py demo_duomenys
```

Sukuria demonstracinį dalyką su 5 studentais, užduotimis, pažymiais ir lankomumu.
Prisijunk per **http://127.0.0.1:8000/admin/** (vartotojas `destytojas`, slaptažodis `demo12345`),
tada atidaryk **http://127.0.0.1:8000/**.

## Naudingos komandos

| Komanda | Ką daro |
|---|---|
| `python manage.py runserver` | Paleidžia programą |
| `python manage.py test` | Paleidžia automatinius testus |
| `python manage.py sync_github` | Atnaujina visų studentų commit'us iš GitHub |
| `python manage.py createsuperuser` | Sukuria administratorių `/admin/` puslapiui |
| `python manage.py demo_duomenys` | Sukuria demonstracinius duomenis |

## Dokumentacija

- [docs/github-oauth.md](docs/github-oauth.md) GitHub OAuth programos sukūrimas
- [docs/kaip-veikia.md](docs/kaip-veikia.md) kaip programa veikia (paaiškinimas paprastai)
