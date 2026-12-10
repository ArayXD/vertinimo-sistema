# Kaip veikia programa (paaiškinimas gynimui)

## Bendra idėja

Django programa veikia pagal **MVT** (Model–View–Template) principą:

- **Model** (`sistema/models.py`) aprašo duomenų bazės lenteles. Django pats sukuria SQLite lenteles pagal šias klases (komanda `migrate`).
- **View** (`sistema/views.py`) yra funkcijos, kurios gauna naršyklės užklausą, paima ar išsaugo duomenis ir grąžina puslapį.
- **Template** (`sistema/templates/sistema/*.html`) yra HTML šablonai su Bootstrap stiliumi, į kuriuos įstatomi duomenys.
- **URL** (`sistema/urls.py`) nurodo, kuris adresas atidaro kurią view funkciją.

Kelias: naršyklė → `urls.py` → funkcija `views.py` → duomenys iš `models.py` → HTML šablonas → naršyklė.

## Failai

| Failas | Paskirtis |
|---|---|
| `config/settings.py` | Nustatymai: duomenų bazė, kalba, GitHub prisijungimas, dėstytojų sąrašas |
| `sistema/models.py` | Duomenų modelis (lentelės) |
| `sistema/views.py` | Visų puslapių logika |
| `sistema/forms.py` | Formos ir įvesties tikrinimas |
| `sistema/roles.py` | Vaidmenys: kas dėstytojas, kas studentas; apsauga `teacher_required` |
| `sistema/github.py` | Darbas su GitHub REST API |
| `sistema/signals.py` | Po prisijungimo atnaujina profilį ir vaidmenį |
| `sistema/tests.py` | 20 automatinių testų |
| `sistema/admin.py` | Administravimo puslapis `/admin/` |
| `sistema/management/commands/` | Komandos `sync_github` ir `demo_duomenys` |

## Duomenų modelis

| Lentelė | Kas tai |
|---|---|
| **Profile** | Vartotojo GitHub vardas, nuotrauka ir vaidmuo (dėstytojas / studentas) |
| **Course** (dalykas) | Pavadinimas, grupė, semestras, **pateikimo nuorodos žetonas**, ar priimami pateikimai |
| **Student** | Eilutė dalyko sąraše: vardas, susieta GitHub paskyra, **pateikta repozitorija**, būsena, paskutinis commit'as |
| **Assessment** (užduotis) | Žurnalo stulpelis (L1, L2, Kolokviumas) su **svoriu %** |
| **Grade** (pažymys) | Studento pažymys už užduotį (0–10) |
| **Lecture** (paskaita) | Data, tema, ar įvyko |
| **AttendanceMark** | Ar studentas buvo paskaitoje |
| **Commit** | Iš GitHub parsiųsti studento commit'ai |
| **Note** (pastaba) | Dėstytojo komentaras arba įvykis („Pateikta repozitorija…") |

Ryšiai: dėstytojas turi daug dalykų; dalykas turi daug studentų, užduočių, paskaitų;
pažymys jungia studentą ir užduotį; lankomumo žymė jungia studentą ir paskaitą.

**Svarbi idėja:** *Student* nėra tas pats kas vartotojas. Dėstytojas įkelia studentų vardų sąrašą,
o studentas, atidaręs nuorodą, pasirenka savo vardą, ir tada eilutė susiejama su jo GitHub paskyra.

## Prisijungimas ir vaidmenys

1. Vartotojas spaudžia „Prisijungti su GitHub". Biblioteka **django-allauth** nukreipia jį į GitHub.
2. GitHub paklausia, ar leisti programai matyti profilį (teisė `read:user`), ir grąžina vartotoją atgal su **žetonu** (OAuth 2.0).
3. allauth sukuria vartotoją ir išsaugo žetoną. Signalas `on_login` nukopijuoja GitHub vardą ir nuotrauką į Profile.
4. Jei GitHub vardas yra nustatyme `TEACHER_LOGINS`, vartotojas gauna **dėstytojo** vaidmenį, kitaip jis **studentas**.
5. Dėstytojo puslapius saugo dekoratorius `@teacher_required`: studentui grąžinama klaida 403.
   Be to, dėstytojas mato tik **savo** dalykus (kito dėstytojo dalykas grąžina 404).

## Pagrindiniai scenarijai

**Dėstytojas sukuria dalyką.** Įveda pavadinimą, grupę, įklijuoja studentų sąrašą. Sistema sugeneruoja
atsitiktinį žetoną (`secrets.token_urlsafe`) ir nuorodą `/j/<žetonas>/`, rodomą su QR kodu.
Nustatymuose prideda užduotis su svoriais (suma turėtų būti 100 %).

**Studentas prisijungia ir pateikia repozitoriją.** Atidaro nuorodą → prisijungia su GitHub →
pasirenka savo vardą (arba „Manęs nėra sąraše", tada dėstytojas turi patvirtinti) →
pasirenka repozitoriją iš sąrašo arba įklijuoja nuorodą. Sistema per GitHub API patikrina, ar
repozitorija **egzistuoja** ir ar **priklauso pačiam studentui**. Svetimos repozitorijos pateikti negalima.
Vienam dalykui pateikiama viena repozitorija.

**Dėstytojas vertina.** Žurnale mato visus studentus: repozitoriją, aktyvumą, būseną ir pažymių langelius.
Įrašo pažymius ir spaudžia „Išsaugoti". Sistema apskaičiuoja **svertinį vidurkį**:

    vidurkis = (pažymys1 × svoris1 + pažymys2 × svoris2 + …) / (svoris1 + svoris2 + …)

Skaičiuojamos tik jau įvertintos užduotys. Pvz. L1 = 10 (40 %), L2 = 5 (60 %): (10·40 + 5·60) / 100 = 7.

**Komentarai ir pateikimas iš naujo.** Studento puslapyje dėstytojas rašo komentarą ir gali nustatyti
būseną „Reikia pataisyti". Studentas mato komentarą savo puslapyje, pataisa darbą ir spaudžia
„Pateikti iš naujo". Visa istorija matoma abiem.

**Lankomumas.** Dėstytojas sukuria paskaitą, pažymi varnelėmis, kas buvo. Neįvykusios paskaitos
neskaičiuojamos. Lankomumo procentas = dalyvauta / įvykusių paskaitų × 100.

**GitHub būsena.** Mygtukas „Atnaujinti iš GitHub" (arba komanda `sync_github`) kiekvienam studentui iškviečia
`GET /repos/{savininkas}/{repo}` ir `GET /repos/{savininkas}/{repo}/commits`, išsaugo commit'us
duomenų bazėje ir nustato aktyvumą:

| Būsena | Sąlyga |
|---|---|
| Aktyvus | paskutinis commit'as per 7 dienas |
| Sulėtėjo | prieš 8–14 dienų |
| Neaktyvus | seniau nei prieš 14 dienų |
| Tuščia repozitorija | commit'ų nėra |
| Nepasiekiama | repozitorija ištrinta arba privati |

**CSV eksportas.** Žurnalas atsisiunčiamas kaip CSV (atsidaro Excel'yje).

## Saugumas

- Slaptažodžių sistema nesaugo: prisijungimas tik per GitHub OAuth.
- Slapti raktai laikomi `.env` faile, ne kode.
- Visos formos apsaugotos CSRF žetonu (Django standartas).
- Dėstytojas mato tik savo dalykus, studentas tik savo pateikimą.
- Prašoma minimali GitHub teisė `read:user`.

## Testavimas

`python manage.py test` paleidžia 20 automatinių testų: svertinio vidurkio, nuorodų atpažinimo,
aktyvumo būsenų, vaidmenų, prisijungimo prie dalyko, repozitorijos pateikimo (sava / svetima / neegzistuojanti),
pažymių įvedimo ir tikrinimo, komentarų ir pateikimo iš naujo, lankomumo, CSV ir puslapių atvėrimo.
GitHub API testuose pakeičiamas netikrais atsakymais (`unittest.mock`), todėl testai nepriklauso nuo interneto.

## Palyginimas su dėstytojo „Labroll" programa

Idėjos paimtos iš Labroll (viena nuoroda dalykui, studentų sąrašas, svertinis žurnalas, aktyvumo būsenos).
Šioje sistemoje papildomai: dėstytojo komentarai ir būsena „Reikia pataisyti" su pateikimu iš naujo,
užduočių trynimas, QR kodas nuorodai, dalyko uždarymas pateikimams. Nėra Edupage tvarkaraščio integracijos
(dalykai ir paskaitos įvedami ranka).
