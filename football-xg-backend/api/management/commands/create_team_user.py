"""Create a non-staff account for the xG Insights frontend."""

from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create a normal xG Insights user (not an admin/superuser)."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        user_model = get_user_model()
        if (
            user_model._default_manager.filter(email__iexact=email).exists()
            or user_model._default_manager.filter(username=email).exists()
        ):
            raise CommandError("An account with that email already exists.")

        password = getpass("Password: ")
        confirmation = getpass("Password (again): ")
        if password != confirmation:
            raise CommandError("Passwords do not match.")
        validate_password(password)

        user = user_model.objects.create_user(
            username=email,
            email=email,
            password=password,
        )
        self.stdout.write(
            self.style.SUCCESS(f"Created non-staff account {user.get_username()}.")
        )
