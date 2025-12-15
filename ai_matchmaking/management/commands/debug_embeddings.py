from django.core.management.base import BaseCommand
from ai_matchmaking.models import ProfileEmbedding, MatchPost, MatchRecommendation
from ai_matchmaking.services import build_profile_text, embed_text
from users.models import UserDetails
import numpy as np

class Command(BaseCommand):
    help = 'Debug embedding generation and similarity calculations'
    
    def add_arguments(self, parser):
        parser.add_argument('--user-id', help='Debug specific user ID')
        parser.add_argument('--post-id', help='Debug specific post ID')

    def handle(self, *args, **options):
        if options['user_id']:
            self.debug_user_embedding(options['user_id'])
        elif options['post_id']:
            self.debug_post_matching(options['post_id'])
        else:
            self.debug_all_embeddings()
    
    def debug_user_embedding(self, user_id):
        try:
            user = UserDetails.objects.get(id=user_id)
            profile_text = build_profile_text(user)
            
            self.stdout.write(f"User: {user.full_name}")
            self.stdout.write(f"Profile text: '{profile_text}'")
            
            embedding = embed_text(profile_text)
            self.stdout.write(f"Embedding shape: {embedding.shape}")
            self.stdout.write(f"Embedding norm: {np.linalg.norm(embedding)}")
            self.stdout.write(f"Embedding preview: {embedding[:5]}")
            
            # Check if embedding exists in DB
            try:
                pe = ProfileEmbedding.objects.get(user=user)
                db_embedding = np.array(pe.vector)
                self.stdout.write(f"DB embedding norm: {np.linalg.norm(db_embedding)}")
                similarity = np.dot(embedding, db_embedding)
                self.stdout.write(f"Similarity with DB: {similarity}")
            except ProfileEmbedding.DoesNotExist:
                self.stdout.write("No embedding found in database")
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {str(e)}"))
    
    def debug_post_matching(self, post_id):
        try:
            post = MatchPost.objects.get(id=post_id)
            post_text = f"{post.title}\n{post.body}"
            
            self.stdout.write(f"Post: {post.title}")
            self.stdout.write(f"Post text: '{post_text}'")
            
            if post.embedding:
                post_embedding = np.array(post.embedding)
                self.stdout.write(f"Post embedding norm: {np.linalg.norm(post_embedding)}")
                
                # Calculate similarities with all users
                similarities = []
                for pe in ProfileEmbedding.objects.all()[:5]:  # Limit to first 5
                    user_embedding = np.array(pe.vector)
                    similarity = np.dot(post_embedding, user_embedding)
                    similarities.append((pe.user.full_name, similarity))
                
                self.stdout.write("Top similarities:")
                for name, sim in sorted(similarities, key=lambda x: x[1], reverse=True):
                    self.stdout.write(f"  {name}: {sim:.4f}")
            else:
                self.stdout.write("Post has no embedding")
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {str(e)}"))
    
    def debug_all_embeddings(self):
        embeddings = ProfileEmbedding.objects.all()
        
        self.stdout.write(f"Total embeddings: {embeddings.count()}")
        
        for pe in embeddings[:10]:  # Show first 10
            user_embedding = np.array(pe.vector)
            norm = np.linalg.norm(user_embedding)
            
            self.stdout.write(
                f"User {pe.user.full_name}: "
                f"norm={norm:.4f}, "
                f"source_text='{pe.source_text[:50]}...'"
            )