"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.apps import AppConfig


class TunisovereignCoreConfig(AppConfig):
    name = "tunisovereign_core"

    def ready(self):
        from . import signals  # noqa: F401  (branche les webhooks n8n)
