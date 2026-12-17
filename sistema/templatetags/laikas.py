"""Lietuviškas „prieš kiek laiko“ užrašas.

Django turi filtrą `timesince`, bet jo lietuviškas vertimas nepilnas,
todėl žurnale rodydavo „2 hours, 15 minutes atgal“. Šis filtras
grąžina trumpą lietuvišką tekstą, pvz., „prieš 2 val. 15 min.“.
Naudojimas šablone: {% load laikas %} ... {{ data|pries }}
"""
from django import template
from django.utils import timezone

register = template.Library()

# Laiko vienetai nuo didžiausio iki mažiausio: (sekundžių skaičius, sutrumpinimas)
VIENETAI = [
    (365 * 24 * 3600, "m."),
    (30 * 24 * 3600, "mėn."),
    (7 * 24 * 3600, "sav."),
    (24 * 3600, "d."),
    (3600, "val."),
    (60, "min."),
]


@register.filter
def pries(data, dabar=None):
    """Grąžina, prieš kiek laiko buvo `data` (du didžiausi vienetai)."""
    if not data:
        return ""
    dabar = dabar or timezone.now()
    sekundes = int((dabar - data).total_seconds())
    if sekundes < 60:
        return "ką tik"

    dalys = []
    for dydis, pavadinimas in VIENETAI:
        kiek, sekundes = divmod(sekundes, dydis)
        if kiek:
            dalys.append(f"{kiek} {pavadinimas}")
        elif dalys:
            break  # po pirmo vieneto imame tik iš karto einantį, kaip Django
        if len(dalys) == 2:
            break
    return "prieš " + " ".join(dalys)
