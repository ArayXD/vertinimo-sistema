"""Signalai: kodas, kuris automatiškai paleidžiamas po tam tikro įvykio."""
from allauth.account.signals import user_logged_in
from django.dispatch import receiver

from .roles import update_profile_from_github


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    """Kiekvieną kartą prisijungus atnaujinamas profilis ir vaidmuo."""
    update_profile_from_github(user)
