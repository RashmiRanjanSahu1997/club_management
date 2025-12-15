from rest_framework import viewsets, mixins
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Prefetch, Q
from django.utils import timezone
from django.conf import settings
from rest_framework import serializers
from .models import ClubAISetting, MatchPost, MatchRecommendation
from .serializers import ClubAISettingSerializer, MatchPostCreateSerializer, MatchRecommendationSerializer, ChatHistorySerializer
from .permissions import IsAppSideUser
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.shortcuts import get_object_or_404
from users.models import UserDetails
from clubs.models import Club, Member
from common.utils.response_handler import success_response ,error_response
from rest_framework import status
from celery.result import AsyncResult
from django.db import transaction
from .tasks import run_matching
from .services import detect_language, translate_text
from users.pagination import CustomPagination

import logging

logger = logging.getLogger(__name__)

class MatchPostViewSet(mixins.CreateModelMixin,
                       mixins.RetrieveModelMixin,
                       mixins.ListModelMixin,
                       viewsets.GenericViewSet):
    queryset = MatchPost.objects.all().select_related("owner")
    permission_classes = [IsAppSideUser]

    def get_serializer_class(self):
        return MatchPostCreateSerializer

    def get_queryset(self):
        # A user sees their own posts only
        return super().get_queryset().filter(owner=self.request.user)

    def get_shared_clubs_message(self, user1_id, user2_id):
        """
        Get shared clubs message between two users
        Returns a single string message
        """
        try:
            # Get clubs for user1 (post owner)
            user1_clubs = set(
                Member.objects.filter(
                    user_id=user1_id, 
                    status='approved'
                ).values_list('club_id', flat=True)
            )
            
            # Get clubs for user2 (recommended user)
            user2_clubs = set(
                Member.objects.filter(
                    user_id=user2_id, 
                    status='approved'
                ).values_list('club_id', flat=True)
            )
            
            # Find common clubs
            common_club_ids = user1_clubs.intersection(user2_clubs)
            
            if not common_club_ids:
                return "no common clubs"
            
            # Get club names for common clubs
            common_clubs = list(Club.objects.filter(
                id__in=common_club_ids, 
                is_active=True
            ).values('name'))
            
            club_count = len(common_clubs)
            
            if club_count == 0:
                return "no common clubs"
            elif club_count == 1:
                # Return the single club name
                return common_clubs[0]['name']
            else:
                # Return "n common clubs" message
                return f"{club_count} common clubs"
                
        except Exception as e:
            logger.error(f"Error in get_shared_clubs_message: {str(e)}")
            return "no common clubs"  # Fallback
        
    def generate_ai_response(self, post, matches_data,request=None):
        """
        Generate AI response for the matches
        """
        ai_response = None
        try:
            from .services import generate_matchmaking_response, generate_offer_matchmaking_response
            club_id = None
            tone_text = None
            try:
                if request is not None:
                    club_id = request.query_params.get("club")
                # fallback: if no club_id passed, try to pick first approved club of post owner
                if not club_id:
                    tone_text = None
                if club_id:
                    tone_text = ClubAISetting.objects.filter(club_id=club_id).values_list("tone", flat=True).first()
            except Exception as e:
                logger.warning(f"Failed to retrieve club tone: {e}")
                tone_text = None
            if post.kind == "need":
                ai_response = generate_matchmaking_response(
                    post_body=post.body,
                    candidates=matches_data,
                    post_kind=post.kind,
                    tone_prompt=tone_text
                )
            elif post.kind == "offer":
                ai_response = generate_offer_matchmaking_response(
                    post_body=post.body,
                    matched_needs=matches_data
                )
            
            logger.info(f"Generated AI response: {ai_response}")
            
        except Exception as e:
            logger.error(f"Error generating AI response: {e}")
            # Fallback AI response
            if len(matches_data) == 0:
                ai_response = "We weren't able to find any matches for your request right now. You might want to try again later or consider broadening your search criteria."
            elif len(matches_data) == 1:
                ai_response = "Great news! I found 1 person who might be able to help with your request!"
            else:
                ai_response = f"Great news! I found {len(matches_data)} people who might be able to help with your request!"
        
        return ai_response
        
    def get_matches_for_post(self, post, request=None):
        """
        A helper method to get the recommendations for a post after it has been processed.
        Includes shared_clubs_message and Dutch translations like in matches().
        """
        qs = (MatchRecommendation.objects
            .filter(post=post)
            .select_related("candidate", "candidate__profile"))

        data = []
        for mr in qs.order_by("-score")[:post.top_k]:
            try:
                # Get profile picture safely
                profile_picture_url = None
                try:
                    if hasattr(mr.candidate, 'profile') and mr.candidate.profile:
                        if mr.candidate.profile.profile_picture:
                            profile_picture_url = mr.candidate.profile.profile_picture
                except Exception as e:
                    logger.warning(f"Error getting profile picture: {e}")

                def build_https_url(file_field):
                    if file_field:
                        url = file_field.url
                        return request.build_absolute_uri(url).replace("http://", "https://")
                    return None

                # Normalize contact_number (null if missing/empty)
                contact_number = None
                if hasattr(mr.candidate, 'profile') and mr.candidate.profile:
                    raw_number = getattr(mr.candidate.profile, "contact_number", None)
                    if raw_number and raw_number.strip():
                        contact_number = raw_number.strip()

                candidate_data = {
                    "id": str(mr.candidate.id),
                    "full_name": mr.candidate.full_name,
                    "profile_picture": build_https_url(profile_picture_url),
                    "job_title": getattr(mr.candidate.profile, "job_title", None) if hasattr(mr.candidate, 'profile') and mr.candidate.profile else None,
                    "email": mr.candidate.email,
                    "contact_number": contact_number
                }

                # Shared clubs
                shared_clubs_message = self.get_shared_clubs_message(
                    user1_id=post.owner.id,
                    user2_id=mr.candidate.id,
                )
                candidate_data["shared_clubs_message"] = shared_clubs_message

                # If Dutch, translate fields
                if getattr(post, "language", "English") == "Dutch":
                    try:
                        from .services import translate_text
                        # Translate job title
                        if candidate_data["job_title"]:
                            candidate_data["job_title"] = translate_text(candidate_data["job_title"], "Dutch")
                    except Exception as e:
                        logger.error(f"Error translating job title: {e}")

                    try:
                        # Translate shared clubs
                        if shared_clubs_message == "no common clubs":
                            shared_clubs_message = "Geen gedeelde clubs"
                        elif shared_clubs_message.lower().endswith(" common clubs"):
                            club_count = int(shared_clubs_message.split()[0])
                            shared_clubs_message = f"{club_count} Clubs gemeen"

                        candidate_data["shared_clubs_message"] = shared_clubs_message
                    except Exception as e:
                        logger.error(f"Error translating shared clubs: {e}")
                        candidate_data["shared_clubs_message"] = "Geen gedeelde clubs"

                data.append({
                    "candidate": candidate_data,
                    "score": round(float(mr.score), 4),
                })

            except Exception as e:
                logger.error(f"Error processing candidate {mr.candidate.id}: {e}")
                continue

        # AI response
        ai_response = self.generate_ai_response(post, data,request=request)

        # Translate ai_result if Dutch
        if getattr(post, "language", "English") == "Dutch" and ai_response:
            try:
                from .services import translate_text
                ai_response = translate_text(ai_response, "Dutch")
            except Exception as e:
                logger.error(f"Error translating ai_result: {e}")

        return {
            "ai_result": ai_response,
            "results": data
        }

    def create(self, request, *args, **kwargs):
        try:
            post_data = request.data
            
            original_body = post_data['body']
            if not original_body.strip() or self.is_gibberish(original_body):
                # Respond with a friendly message if the user hasn't asked a proper question
                return Response({
                    "ai_result": "Hello! I'm here to assist you.",
                    "status_message": True,
                    "total_matches": 0
                })


            # Detect language
            language = detect_language(original_body)

            # Default: body_for_matching = original
            body_for_matching = original_body

            # If Dutch → translate to English for embeddings/matching
            if language == "Dutch":
                body_for_matching = translate_text(original_body, "English")

            # Create the post with original body
            post = MatchPost.objects.create(
                owner=request.user,
                kind=post_data['kind'],
                body=original_body,
                top_k=post_data.get('top_k', 20),
                language=language
            )

            # temporarily replace body with English text for embeddings ---
            if language == "Dutch":
                post.body = body_for_matching
                post.save(update_fields=["body"])

            # Trigger matching task (runs on translated body if Dutch)
            result = run_matching.apply_async(args=[str(post.id)])
            task_result = AsyncResult(result.id)
            task_result.get(timeout=60)

            # Restore the original Dutch body so history/chat shows it correctly
            if language == "Dutch":
                post.body = original_body
                post.save(update_fields=["body"])

            # Fetch matches
            recommendations = self.get_matches_for_post(post,  request=request)
            
            # Save AI response and response time
            post.ai_response = recommendations['ai_result']
            post.response_retrieved_at = timezone.localtime(timezone.now()).isoformat()
            post.save(update_fields=['ai_response', 'response_retrieved_at'])

            response_data = {
                "ai_result": recommendations['ai_result'],
                "results": recommendations['results'],
                "post_type": post.kind,
                "status_message": True,
                "total_matches": len(recommendations['results']),
                "post_created_at": timezone.localtime(post.created_at).isoformat(),
                "response_retrieved_at": timezone.localtime(timezone.now()).isoformat(),
            }

            return Response(response_data, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({
                "error": str(e),
                "status_message": False,
                "post_type": "unknown",
                "total_matches": 0,
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
    def is_gibberish(self, text):
        """
        Simple check for gibberish: 
        Treats text as gibberish if it's too short or doesn't contain alphabetic characters.
        """
        import re
        # If the text is too short or contains only numbers and special characters, consider it gibberish
        if len(text) < 0  or not re.search(r'[a-zA-Z]', text):
            return True
        return False


    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        try:
            logger.debug(f"Getting matches for post {pk}")
            post = self.get_object()
            logger.debug(f"Found post {post.id} of kind {post.kind}")
            
            # Store the current time when response is retrieved
            response_time = timezone.now()

            qs = (MatchRecommendation.objects
                .filter(post=post)
                .select_related("candidate", "candidate__profile"))
            
            logger.debug(f"Found {qs.count()} recommendations")

            data = []
            for mr in qs.order_by("-score")[:post.top_k]:
                try:
                    logger.debug(f"Processing recommendation for candidate {mr.candidate.id}")
                    
                    # Get profile picture safely
                    profile_picture_url = None
                    try:
                        if hasattr(mr.candidate, 'profile') and mr.candidate.profile:
                            if mr.candidate.profile.profile_picture:
                                profile_picture_url = mr.candidate.profile.profile_picture
                    except Exception as e:
                        logger.warning(f"Error getting profile picture: {e}")

                    def build_https_url(file_field):
                        if file_field:
                            url = file_field.url
                            return request.build_absolute_uri(url).replace("http://", "https://")
                        return None
                    
                    candidate_data = {
                        "id": str(mr.candidate.id),
                        "full_name": mr.candidate.full_name,
                        "profile_picture": build_https_url(profile_picture_url),
                        "job_title": getattr(mr.candidate.profile, "job_title", None) if hasattr(mr.candidate, 'profile') and mr.candidate.profile else None,
                        # "job_description": getattr(mr.candidate.profile, "job_description", None) if hasattr(mr.candidate, 'profile') and mr.candidate.profile else None,
                        "email": mr.candidate.email,
                        "contact_number": mr.candidate.profile.contact_number,
                    }
                    shared_clubs_message = self.get_shared_clubs_message(
                        user1_id=post.owner.id,
                        user2_id=mr.candidate.id,
                    )
                    candidate_data["shared_clubs_message"] = shared_clubs_message
                    # If the post language is Dutch, translate job_title and shared_clubs_message
                    if getattr(post, "language", "English") == "Dutch":
                        try:
                            from .services import translate_text
                            # Translate job title to Dutch
                            candidate_data["job_title"] = translate_text(candidate_data["job_title"], "Dutch")
                            logger.info(f"Translated job title: {candidate_data['job_title']}")
                        except Exception as e:
                            logger.error(f"Error translating job title to Dutch: {e}")
                        
                        # Translate shared clubs message
                        try:
                            shared_clubs_message = self.get_shared_clubs_message(
                                user1_id=post.owner.id,
                                user2_id=mr.candidate.id
                            )
                            
                            # Translate based on conditions for shared clubs
                            if shared_clubs_message == "no common clubs":
                                shared_clubs_message = "Geen gedeelde clubs"
                            elif shared_clubs_message.lower().endswith(" common clubs"):
                                club_count = int(shared_clubs_message.split()[0])  # Extract the number of clubs
                                shared_clubs_message = f"{club_count} Clubs gemeen"
                            
                            candidate_data["shared_clubs_message"] = shared_clubs_message
                        
                        except Exception as e:
                            logger.error(f"Error processing shared clubs message: {e}")
                            candidate_data["shared_clubs_message"] = "Geen gedeelde clubs"  # Fallback

                    data.append({
                        "candidate": candidate_data,
                        "score": round(float(mr.score), 4),
                        # "why": mr.reason or f"High semantic similarity (score: {mr.score:.3f})",
                        # "match_method": mr.meta.get("method", "unknown") if mr.meta else "unknown"
                    })
                
                except Exception as e:
                    logger.error(f"Error processing candidate {mr.candidate.id}: {e}")
                    continue
            
            logger.debug(f"Processed {len(data)} recommendations")
            
            # Generate AI response using OpenAI
            ai_response = None
            try:
                from .services import generate_matchmaking_response, generate_offer_matchmaking_response
                
                if post.kind == "need":
                    ai_response = generate_matchmaking_response(
                        post_body=post.body,
                        candidates=data,
                        post_kind=post.kind
                    )
                elif post.kind == "offer":
                    ai_response = generate_offer_matchmaking_response(
                        post_body=post.body,
                        matched_needs=data
                    )
                
                logger.info(f"Generated AI response: {ai_response}")
                
            except Exception as e:
                logger.error(f"Error generating AI response: {e}")
                # Fallback AI response
                if len(data) == 0:
                    ai_response = "We weren't able to find any matches for your request right now. You might want to try again later or consider broadening your search criteria."
                elif len(data) == 1:
                    ai_response = "Great news! I found 1 person who might be able to help with your request!"
                else:
                    ai_response = f"Great news! I found {len(data)} people who might be able to help with your request!"
            
            # If the original post was Dutch, return ai_result in Dutch
            try:
                if getattr(post, "language", "English") == "Dutch" and ai_response:
                    from .services import translate_text  # local import avoids module import errors
                    ai_response = translate_text(ai_response, "Dutch")
                    logger.info("ai_result translated to Dutch")
            except Exception as e:
                logger.error(f"Error translating ai_result to Dutch: {e}")
            
             # UPDATE POST with AI response and response time
            try:
                post.ai_response = ai_response
                post.response_retrieved_at = response_time
                post.save(update_fields=['ai_response', 'response_retrieved_at'])
                logger.info(f"Updated post {post.id} with AI response and response time")
            except Exception as e:
                logger.error(f"Error updating post with response data: {e}")

            post_created_at = timezone.localtime(post.created_at).isoformat()  
            response_retrieved_at = timezone.localtime(post.response_retrieved_at).isoformat()

            # Construct response with AI-generated message
            response_data = {
                "ai_result": ai_response,
                "results": data,
                "post_type": post.kind,
                "status_message": True,
                "total_matches": len(data),
                "post_created_at": post_created_at,
                "response_retrieved_at": response_retrieved_at,
            }
            
            return Response(response_data)
            
        except Exception as e:
            logger.error(f"Major error in matches endpoint: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return Response({
                "error": str(e),
                "ai_result": "Sorry, we encountered an error while processing your request. Please try again later.",
                "results": [],
                "status_message": False,
                "post_type": "unknown",
                "total_matches": 0,
                "post_created_at": None,
                "response_retrieved_at": timezone.now().isoformat(),
            }, status=500)

    @action(detail=False, methods=["get"], url_path="chat-history")
    def chat_history(self, request):
        """
        Get complete chat history for the authenticated user
        Shows all posts with their timestamps and AI responses
        """
        try:
            user = request.user
            logger.info(f"Getting chat history for user {user.id}")

            # Get all posts by the user with recommendations
            user_posts = (
                MatchPost.objects
                .filter(owner=user)
                .prefetch_related('recommendations__candidate__profile')
                .order_by('-created_at')   # oldest → newest
            )

            # Apply pagination
            paginator = CustomPagination()
            page = paginator.paginate_queryset(user_posts, request)

            conversations = []
            for post in page:
                recommendations = post.recommendations.select_related(
                    'candidate', 'candidate__profile'
                ).all()

                matches_data = []
                for rec in recommendations[:post.top_k]:
                    try:
                        contact_number = None
                        if hasattr(rec.candidate, 'profile') and rec.candidate.profile:
                            raw_number = getattr(rec.candidate.profile, "contact_number", None)
                            if raw_number and raw_number.strip():
                                contact_number = raw_number.strip()
                        candidate_data = {
                            "id": str(rec.candidate.id),
                            "full_name": rec.candidate.full_name,
                            "job_title": getattr(rec.candidate.profile, "job_title", None)
                            if hasattr(rec.candidate, 'profile') and rec.candidate.profile else None,
                            "email": rec.candidate.email,
                            "contact_number": contact_number,
                            "shared_clubs_message": self.get_shared_clubs_message(
                                user1_id=post.owner.id,
                                user2_id=rec.candidate.id,
                            ),
                        }
                        matches_data.append({
                            "candidate": candidate_data,
                            "score": round(float(rec.score), 4),
                        })
                    except Exception as e:
                        logger.error(f"Error processing recommendation in chat history: {e}")
                        continue

                conversation_item = {
                    "post_id": post.id,
                    "post_kind": post.kind,
                    "post_body": post.body,
                    "post_language": post.language,
                    "post_created_at": post.created_at,  # From when post was created
                    "response_retrieved_at": post.response_retrieved_at,  # When user got the response
                    "ai_response": post.ai_response,
                    "total_matches": len(matches_data),
                    "matches": matches_data,
                }
                conversations.append(conversation_item)

            # Last activity
            last_activity = None
            if conversations:
                post_times = [conv["post_created_at"] for conv in conversations]
                response_times = [conv["response_retrieved_at"] for conv in conversations if conv["response_retrieved_at"]]
                all_times = post_times + response_times
                if all_times:
                    last_activity = max(all_times)

            # Wrap response with paginator
            paginated_response = paginator.get_paginated_response(conversations)
            paginated_data = paginated_response.data
            paginated_data["last_activity"] = last_activity
            paginated_data["user_id"] = user.id
            paginated_data["total_conversations"] = user_posts.count()
            paginated_data["status_message"] = True
            
            return Response(paginated_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error getting chat history: {e}")
            return error_response(
                errors=f"Failed to retrieve chat history: {str(e)}",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



class ClubAISettingAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]  # replace/add your permission class here

    def get(self, request, *args, **kwargs):
        club_id = request.query_params.get("club")
        if not club_id:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Missing query param 'club'.",
                "status_message": False,
                "data": None
            }, status=status.HTTP_400_BAD_REQUEST)

        setting = ClubAISetting.objects.filter(club_id=club_id).first()
        if not setting:
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Club AI setting not found.",
                "status_message": True,
                "data": {}
            }, status=status.HTTP_200_OK)

        serializer = ClubAISettingSerializer(setting)
        return Response({
            "status": status.HTTP_200_OK,
            "message": "Club AI setting retrieved successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        """
        Upsert behavior:
         - If a ClubAISetting for the provided 'club' exists -> update its 'tone'
         - Else -> create a new ClubAISetting
        Body: { "club": "<uuid>", "tone": "..." }
        """
        club_id = request.data.get("club")
        tone = request.data.get("tone")

        if not club_id or tone is None:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Both 'club' and 'tone' are required.",
                "status_message": False,
                "data": None
            }, status=status.HTTP_400_BAD_REQUEST)

        # Try find existing setting
        setting = ClubAISetting.objects.filter(club_id=club_id).first()

        if setting:
            # Update existing record
            setting.tone = tone
            setting.save(update_fields=["tone"])
            serializer = ClubAISettingSerializer(setting)
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Club AI tone updated successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        else:
            # Create new record
            serializer = ClubAISettingSerializer(data={"club": club_id, "tone": tone})
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response({
                "status": status.HTTP_201_CREATED,
                "message": "Club AI setting created successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_201_CREATED)



    # # OPTIONAL: Add health check endpoint
    # @action(detail=False, methods=["get"], url_path="system-health")
    # def system_health(self, request):
    #     """Get system health including Chroma status"""
    #     try:
    #         from .services import chroma_health_check
            
    #         health = chroma_health_check()
            
    #         # Test OpenAI connection
    #         openai_status = "healthy"
    #         try:
    #             import openai
    #             from django.conf import settings
    #             from openai import OpenAI

    #             client = OpenAI(api_key=settings.OPENAI_API_KEY)
    #             # Quick test call to check API key and connectivity
    #             openai.api_key = settings.OPENAI_API_KEY
    #             response = client.chat.completions.create(
    #                 model="gpt-4o-mini",
    #                 messages=[{"role": "user", "content": "test"}],
    #                 max_tokens=1
    #             )
    #             openai_status = "healthy"
    #         except Exception as e:
    #             logger.error(f"OpenAI health check failed: {e}")
    #             openai_status = f"error: {str(e)}"
            
    #         return Response({
    #             "chroma_status": health,
    #             "openai_status": openai_status,
    #             "system_status": "operational" if health.get("status") == "healthy" and openai_status == "healthy" else "degraded"
    #         })
            
    #     except Exception as e:
    #         logger.error(f"System health check failed: {e}")
    #         return Response({
    #             "error": str(e),
    #             "system_status": "error"
    #         }, status=500)

    # # Optional: Add endpoint to test AI response generation
    # @action(detail=False, methods=["post"], url_path="test-ai-response")
    # def test_ai_response(self, request):
    #     """Test endpoint for AI response generation"""
    #     try:
    #         post_body = request.data.get('post_body', 'I need help with software development')
    #         mock_candidates = request.data.get('candidates', [])
            
    #         # If no mock candidates provided, create some sample data
    #         if not mock_candidates:
    #             mock_candidates = [
    #                 {
    #                     "candidate": {
    #                         "id": "test-1",
    #                         "full_name": "Test User 1",
    #                         "job_title": "Software Engineer",
    #                         "shared_clubs_message": "2 common clubs"
    #                     },
    #                     "score": 0.85
    #                 },
    #                 {
    #                     "candidate": {
    #                         "id": "test-2", 
    #                         "full_name": "Test User 2",
    #                         "job_title": "Full Stack Developer",
    #                         "shared_clubs_message": "no common clubs"
    #                     },
    #                     "score": 0.72
    #                 }
    #             ]
            
    #         from .services import generate_matchmaking_response
            
    #         ai_response = generate_matchmaking_response(
    #             post_body=post_body,
    #             candidates=mock_candidates,
    #             post_kind="need"
    #         )
            
    #         return Response({
    #             "ai_response": ai_response,
    #             "input_post_body": post_body,
    #             "input_candidates_count": len(mock_candidates),
    #             "status": "success"
    #         })
            
    #     except Exception as e:
    #         logger.error(f"AI response test failed: {e}")
    #         return Response({
    #             "error": str(e),
    #             "status": "failed"
    #         }, status=500)