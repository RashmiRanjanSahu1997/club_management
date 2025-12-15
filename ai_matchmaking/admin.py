from django.contrib import admin

# Register your models here.
from .models import MatchPost, MatchRecommendation, ProfileEmbedding, FaissIndexMeta

admin.site.register(MatchPost)
admin.site.register(MatchRecommendation)
admin.site.register(ProfileEmbedding)
admin.site.register(FaissIndexMeta)