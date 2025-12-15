from django.core.management.base import BaseCommand
from ai_matchmaking.services import chroma_health_check

class Command(BaseCommand):
    help = 'Check Chroma database health'

    def handle(self, *args, **options):
        health = chroma_health_check()
        
        if health['status'] == 'healthy':
            self.stdout.write(self.style.SUCCESS(f'Chroma is healthy: {health}'))
        else:
            self.stdout.write(self.style.ERROR(f'Chroma has issues: {health}'))