import uuid, os
from django.db import models
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone

User = settings.AUTH_USER_MODEL

class MatchPost(models.Model):
    KIND = (("need","Need"),("offer","Offer"))
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="match_posts")
    kind = models.CharField(max_length=10, choices=KIND)

    body = models.TextField()
    # computed fields
    embedding = ArrayField(models.FloatField(), size=384, blank=True, null=True)  # dim depends on model
    processed_at = models.DateTimeField(null=True, blank=True)
    top_k = models.PositiveIntegerField(default=20)
    created_at = models.DateTimeField(auto_now_add=True)
    # chroma_stored = models.BooleanField(default=False)
    language = models.CharField(max_length=20, default="English")
    ai_response = models.TextField(blank=True, null=True)  # Store the AI response
    response_retrieved_at = models.DateTimeField(null=True, blank=True)  # When user got the response

    class Meta:
        ordering = ["-created_at"]

class ProfileEmbedding(models.Model):
    """
    One row per *candidate* user (built from UserProfile text + signals).
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="ai_embedding")
    dim = models.PositiveIntegerField(default=384)
    vector = ArrayField(models.FloatField(), size=384)
    source_text = models.TextField()  # cached text used to create embedding
    updated_at = models.DateTimeField(auto_now=True)
    # chroma_stored = models.BooleanField(default=False)

class MatchRecommendation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(MatchPost, on_delete=models.CASCADE, related_name="recommendations")
    candidate = models.ForeignKey(User, on_delete=models.CASCADE, related_name="ai_recommended_for")
    score = models.FloatField()  # cosine similarity
    reason = models.TextField(blank=True)  # short why (LLM or heuristic)
    meta = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("post","candidate")

class FaissIndexMeta(models.Model):
    """
    Persist FAISS index per club (or global). Keep a simple id_map JSON so we can map FAISS ids back to user ids.
    """
    dim = models.PositiveIntegerField(default=384)
    index_path = models.CharField(max_length=512, unique=True)      # e.g., MEDIA_ROOT/ai_indexes/club_<uuid>.index
    id_map = models.JSONField()                        # list of user UUIDs in FAISS row order
    ntotal = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def filename(self):
        return os.path.basename(self.index_path)
    

class ClubAISetting(models.Model):
    """
    Minimal per-club AI tone. Only the club and tone fields as requested.
    """
    # default PK (id) is created automatically
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.OneToOneField("clubs.Club", on_delete=models.CASCADE, related_name="ai_setting")
    tone = models.TextField(help_text="Free-text tone/prompt instructions for the club's AI voice.")

    def __str__(self):
        # Keep __str__ simple
        try:
            return f"{self.club.name} AI tone"
        except Exception:
            return "ClubAISetting"