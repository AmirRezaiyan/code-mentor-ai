import asyncio
from django.core.management.base import BaseCommand
from bot.bot import start_bot


class Command(BaseCommand):
    help = "Run Telegram Bot"

    def handle(self, *args, **options):
        self.stdout.write("🤖 Dev Mentor Bot is running...")
        asyncio.run(start_bot())
