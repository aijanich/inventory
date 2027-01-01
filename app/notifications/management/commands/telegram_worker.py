from django.core.management.base import BaseCommand

from notifications.bot import run


class Command(BaseCommand):
    help = "Process Telegram messages and pending inventory alerts"

    def handle(self, *args, **options):
        run()
