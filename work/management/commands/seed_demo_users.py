import secrets
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Create non-staff demo users with unique random passwords. Existing accounts are not modified."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        for username, first, last in (
            ("oscar", "Oscar", "Jiménez"),
            ("steff", "Steff", "Aird"),
            ("esteban", "Esteban", "Álvarez"),
        ):
            if User.objects.filter(username__iexact=username).exists():
                self.stdout.write(f"{username}: already exists; unchanged.")
                continue
            password = secrets.token_urlsafe(24)
            User.objects.create_user(username=username, first_name=first, last_name=last, password=password)
            self.stdout.write(self.style.SUCCESS(f"{username}: {password}"))
        self.stdout.write("Store new passwords securely; they are displayed only when accounts are created.")
