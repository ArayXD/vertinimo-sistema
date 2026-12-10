# GitHub OAuth programos sukūrimas (žingsnis po žingsnio)

Kad studentai ir dėstytojas galėtų prisijungti mygtuku „Prisijungti su GitHub",
GitHub'e reikia užregistruoti mūsų programą. Tai daroma vieną kartą, užtrunka ~3 min.

## 1. Sukurk OAuth programą

1. Prisijunk prie GitHub ir atidaryk: https://github.com/settings/developers
   (arba: nuotrauka dešinėje viršuje → **Settings** → kairėje apačioje **Developer settings** → **OAuth Apps**).
2. Spausk **New OAuth App** (arba **Register a new application**).
3. Užpildyk laukus:

   | Laukas | Ką įrašyti |
   |---|---|
   | Application name | `Darbų pateikimas (kūrimas)` |
   | Homepage URL | `http://127.0.0.1:8000` |
   | Application description | nebūtina |
   | Authorization callback URL | `http://127.0.0.1:8000/accounts/github/login/callback/` |
   | Enable Device Flow | nežymėti |

4. Spausk **Register application**.

## 2. Nukopijuok raktus

1. Atsidariusiame puslapyje matysi **Client ID**. Nukopijuok jį.
2. Spausk **Generate a new client secret**. GitHub gali paprašyti patvirtinti slaptažodžiu.
3. Nukopijuok **Client secret** iš karto: GitHub jį parodo tik vieną kartą.

## 3. Įrašyk raktus į programą

Projekto aplanke nukopijuok failą `.env.example` į `.env` ir įrašyk:

```
GITHUB_CLIENT_ID=čia_tavo_client_id
GITHUB_CLIENT_SECRET=čia_tavo_client_secret
TEACHER_LOGINS=ArayXD
```

`TEACHER_LOGINS` yra GitHub vardai, kurie gaus dėstytojo vaidmenį. Testuojant įrašyk savo vardą.
Norėdamas pamatyti studento vaizdą, prisijunk kita GitHub paskyra (arba laikinai išimk savo vardą iš sąrašo,
o vaidmenį pakeisk administravimo puslapyje `/admin/` → Profiliai).

## 4. Patikrink

Paleisk programą (`python manage.py runserver`), naršyklėje atidaryk **http://127.0.0.1:8000**
(būtent 127.0.0.1, ne localhost, nes GitHub tikrina, ar adresas sutampa su callback URL)
ir spausk „Prisijungti su GitHub". GitHub paklaus, ar leidi programai matyti tavo profilį: spausk **Authorize**.

## Svarbu

- **Client secret niekada nekelk į GitHub repozitoriją.** Jis saugomas tik faile `.env`, kuris įrašytas į `.gitignore`.
- Programa prašo tik `read:user` teisės: ji mato tik viešą profilį ir viešas repozitorijas, negali nieko keisti.
- Kai programą įkelsi į serverį (pvz. PythonAnywhere ar Railway), sukurk antrą OAuth programą su serverio adresu
  (pvz. `https://vardas.pythonanywhere.com/accounts/github/login/callback/`).

## Dažnos klaidos

| Klaida | Ką daryti |
|---|---|
| „The redirect_uri is not associated with this application" | Callback URL GitHub'e nesutampa. Atidaryk programą per `http://127.0.0.1:8000`, ne `localhost`. |
| „Third-Party Login Failure" | Neteisingas Client ID arba secret faile `.env`. Patikrink ir paleisk serverį iš naujo. |
| Prisijungus rodomas studento vaizdas, nors esi dėstytojas | Tavo GitHub vardas neįrašytas į `TEACHER_LOGINS`. Įrašyk, paleisk serverį iš naujo, atsijunk ir prisijunk vėl. |
