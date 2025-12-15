from django.core.management.base import BaseCommand
from django.utils import timezone
from ai_matchmaking.tasks import migrate_to_chroma

class Command(BaseCommand):
    help = 'Migrate existing embeddings from FAISS to Chroma'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Starting migration to Chroma...'))
        
        result = migrate_to_chroma()
        
        self.stdout.write(
            self.style.SUCCESS(
                f'Migration completed: {result["users"]} users, {result["posts"]} posts'
            )
        )