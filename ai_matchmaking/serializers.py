from rest_framework import serializers
from .models import ClubAISetting, MatchPost, MatchRecommendation
from users.models import UserDetails, UserProfile
from clubs.models import Club, Member
from .services import detect_language, translate_text, enrich_query_with_llm

class MatchPostCreateSerializer(serializers.ModelSerializer):
    post_created_at = serializers.DateTimeField(source='created_at', read_only=True)
    
    class Meta:
        model = MatchPost
        fields = ["id","kind","body","top_k", "post_created_at"]

    def validate_body(self, value):
        """Ensure body has meaningful content"""
        if not value or len(value.strip()) < 10:
            raise serializers.ValidationError("Please provide at least 10 characters describing your need or offer.")
        
        if len(value.strip()) > 2000:
            raise serializers.ValidationError("Description is too long. Please keep it under 2000 characters.")
            
        return value.strip()

    def create(self, validated):
        req = self.context["request"]

        # detect/normalize input language
        incoming_body = validated["body"]
        lang = detect_language(incoming_body)
        body_for_processing = (
            translate_text(incoming_body, "English") if lang == "Dutch" else incoming_body
        )
        enriched_query = enrich_query_with_llm(body_for_processing)
        post = MatchPost.objects.create(
            owner=req.user,
            kind=validated["kind"],
            body=enriched_query,      # always English for embeddings/matching
            top_k=validated.get("top_k", 20),
            language=lang,                 # remember original language for ai_result
        )
        
        # fire async pipeline
        from .tasks import compute_post_embedding, run_matching
        compute_post_embedding.delay(str(post.id))
        run_matching.delay(str(post.id))

        return post

class CompactCandidateSerializer(serializers.ModelSerializer):
    job_title = serializers.SerializerMethodField()

    class Meta:
        model = UserDetails
        fields = ["id","full_name","job_title"]

    def get_job_title(self, obj):
        try:
            return obj.profile.job_title
        except UserProfile.DoesNotExist:
            return None

class MatchRecommendationSerializer(serializers.ModelSerializer):
    candidate = CompactCandidateSerializer()
    why = serializers.CharField(source="reason", allow_null=True)
    score = serializers.FloatField()

    class Meta:
        model = MatchRecommendation
        fields = ["candidate","score","why"]

class ChatHistoryItemSerializer(serializers.Serializer):
    post_id = serializers.UUIDField()
    post_kind = serializers.CharField()
    post_body = serializers.CharField()
    post_language = serializers.CharField()
    post_created_at = serializers.DateTimeField()
    ai_response = serializers.CharField(allow_null=True)
    response_retrieved_at = serializers.DateTimeField(allow_null=True)
    total_matches = serializers.IntegerField()
    matches = serializers.ListField(allow_empty=True)

class ChatHistorySerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    total_conversations = serializers.IntegerField()
    conversations = ChatHistoryItemSerializer(many=True)
    last_activity = serializers.DateTimeField(allow_null=True)


class ClubAISettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClubAISetting
        fields = ["club", "tone"]