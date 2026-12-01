import os
import django
from django.core.management import call_command

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "portfolio_backend.settings")
django.setup()

from api.models import Project

if Project.objects.exists():
    print("Database already contains data. Skipping seed to preserve user changes.")
else:
    call_command("setup_initial_data")
    print("Database seeded via setup_initial_data!")
