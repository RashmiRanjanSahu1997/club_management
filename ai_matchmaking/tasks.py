# tasks.py - Updated with AI matching privacy controls

from celery import shared_task
from django.db import transaction
from django.utils import timezone
from numpy import asarray
import numpy as np
import logging

from users.models import UserDetails, UserProfile
from .models import ProfileEmbedding, MatchPost, MatchRecommendation
from .services import (
    build_profile_text, detect_language, embed_text,
    build_faiss_index_for_users, search_users_faiss, search_need_posts_faiss,
    check_ai_matching_eligibility, translate_text, normalize_text
)

logger = logging.getLogger(__name__)

@shared_task
def upsert_user_embedding(user_id):
    """Generate embedding, save to Postgres, rebuild FAISS"""
    try:
        try:
            user = UserDetails.objects.get(id=user_id)
        except UserDetails.DoesNotExist:
            logger.warning(f"Skipping embedding: User {user_id} does not exist anymore.")
            return False
 
        text = build_profile_text(user)
        vec = embed_text(text)
        vec = vec / np.linalg.norm(vec)
 
        ProfileEmbedding.objects.update_or_create(
            user=user,
            defaults={"dim": len(vec), "vector": vec.tolist(), "source_text": text}
        )
 
        # Rebuild FAISS index
        build_faiss_index_for_users()
        logger.info(f"User {user_id} embedding updated + FAISS index rebuilt")
        return True
 
    except Exception as e:
        logger.error(f"Unexpected error upserting embedding for user {user_id}: {e}")
        return False


@shared_task
def compute_post_embedding(post_id):
    """Embed a MatchPost with enrichment and save to Postgres"""
    try:
        from .services import enrich_query_with_llm
        
        post = MatchPost.objects.get(id=post_id)
        text = post.body.strip()
        
        # ✅ NEW: Enrich the query before embedding
        try:
            enriched_text = enrich_query_with_llm(text)
            # Combine original and enriched for better semantic coverage
            combined_text = f"{text} {enriched_text}"
            logger.info(f"Enriched post {post_id}: '{text}' -> '{enriched_text}'")
        except Exception as e:
            logger.warning(f"Failed to enrich post {post_id}, using original: {e}")
            combined_text = text
        
        normalized_text = normalize_text(combined_text)
        vec = embed_text(normalized_text)
        vec = vec / np.linalg.norm(vec)
        
        post.embedding = vec.tolist()
        post.processed_at = timezone.now()
        post.save(update_fields=["embedding", "processed_at"])
        return True
    except Exception as e:
        logger.error(f"Error computing post embedding {post_id}: {e}")
        return False

@shared_task
def run_matching(post_id):
    """Run FAISS matching"""
    try:
        post = MatchPost.objects.get(id=post_id)
        if not post.embedding:
            compute_post_embedding(post_id)
            post.refresh_from_db()

        MatchRecommendation.objects.filter(post=post).delete()

        if post.kind == "need":
            return match_need_with_users_faiss(post)
        elif post.kind == "offer":
            return match_offer_with_needs_faiss(post)
        return False
    except Exception as e:
        logger.error(f"Error in run_matching {post_id}: {e}")
        return False

def match_need_with_users_faiss(post):
    query_vec = np.asarray(post.embedding, dtype="float32")
    query_vec = query_vec / np.linalg.norm(query_vec)
    similar_users = search_users_faiss(query_vec, exclude_user_id=str(post.owner_id), top_k=post.top_k, threshold=0.35)
    created = 0
    for rank, result in enumerate(similar_users, 1):
        if not check_ai_matching_eligibility(result["user_id"], str(post.owner_id)):
            continue
        MatchRecommendation.objects.create(
            post=post,
            candidate_id=result["user_id"],
            score=result["similarity"],
            reason=f"Profile matches your need (similarity {result['similarity']:.3f})",
            meta={"rank": rank, "match_type": "need_to_user", "method": "faiss"}
        )
        created += 1
    return created

def match_offer_with_needs_faiss(post):
    query_vec = np.asarray(post.embedding, dtype="float32")
    query_vec = query_vec / np.linalg.norm(query_vec)
    similar_posts = search_need_posts_faiss(query_vec, exclude_owner_id=str(post.owner_id), top_k=post.top_k)
    created = 0
    for rank, result in enumerate(similar_posts, 1):
        # if result["similarity"] < 0.4:
        #     continue
        MatchRecommendation.objects.create(
            post=post,
            candidate_id=result["metadata"]["owner_id"],
            score=result["similarity"],
            reason=f"Their need matches your offer: {result['metadata']['body_preview']}",
            meta={"rank": rank, "match_type": "offer_to_need", "method": "faiss"}
        )
        created += 1
    return created



# @shared_task
# def upsert_user_embedding(user_id):
#     """Create/update user embedding and store in both PostgreSQL and Chroma"""
#     try:
#         u = UserDetails.objects.get(id=user_id)
#         text = build_profile_text(u)
        
#         logger.info(f"Embedding text for user {user_id}: '{text[:100]}...'")
        
#         if not text.strip():
#             logger.warning(f"Empty text for user {user_id}, using fallback")
#             text = f"User {u.full_name or 'Unknown'}"
        
#         vec = embed_text(text)
#         vec = vec / np.linalg.norm(vec)  # Normalize
        
#         # Store in PostgreSQL (keep for backward compatibility)
#         ProfileEmbedding.objects.update_or_create(
#             user=u, 
#             defaults={
#                 "dim": len(vec), 
#                 "vector": vec.tolist(), 
#                 "source_text": text
#             }
#         )
        
#         # Store in Chroma (primary vector storage)
#         user_details = {
#             'full_name': u.full_name,
#             'job_title': getattr(u.profile, 'job_title', '') if hasattr(u, 'profile') else ''
#         }
#         store_user_embedding_in_chroma(user_id, vec, text, user_details)
        
#         logger.info(f"Successfully stored user {user_id} embedding in both PostgreSQL and Chroma")
#         return {
#             "user_id": str(u.id),
#             "status_message": True,
#             "message": "Successfully stored user embedding"
#         }
        
#     except Exception as e:
#         logger.error(f"Error creating embedding for user {user_id}: {str(e)}")
#         return {
#             "user_id": user_id,
#             "status_message": False,
#             "error": str(e)
#         }

# @shared_task
# def compute_post_embedding(post_id):
#     """Compute post embedding and store in both PostgreSQL and Chroma"""
#     try:
#         post = MatchPost.objects.get(id=post_id)
#         text = post.body.strip()
        
#         logger.info(f"Computing embedding for post {post_id}: '{text[:100]}...'")
        
#         if not text:
#             logger.error(f"Empty body for post {post_id}")
#             return str(post.id)
        
#         vec = embed_text(text)
#         vec = vec / np.linalg.norm(vec)  # Normalize
        
#         # Store in PostgreSQL (keep for backward compatibility)
#         post.embedding = vec.tolist()
#         post.processed_at = timezone.now()
#         post.save(update_fields=["embedding", "processed_at"])
        
#         # Store in Chroma (primary vector storage)
#         post_data = {
#             'owner_id': str(post.owner_id),
#             'kind': post.kind,
#             'body': post.body,
#             'created_at': post.created_at
#         }
#         store_post_embedding_in_chroma(str(post_id), vec, post_data)
        
#         logger.info(f"Successfully computed and stored embedding for post {post_id}")
#         return {
#             "post_id": str(post.id),
#             "status_message": True,
#             "message": "Successfully computed and stored embedding"
#         }
        
#     except Exception as e:
#         logger.error(f"Error computing embedding for post {post_id}: {str(e)}")
#         return {
#             "post_id": post_id,
#             "status_message": False,
#             "error": str(e)
#         }

# @shared_task
# def run_matching(post_id):
#     """Run matching using Chroma vector search with AI privacy controls"""
#     try:
#         post = MatchPost.objects.select_related("owner").get(id=post_id)

#         # Ensure post has embedding
#         if not post.embedding:
#             compute_post_embedding(post.id)
#             post.refresh_from_db()
        
#         # Clear old recommendations
#         MatchRecommendation.objects.filter(post=post).delete()
        
#         # Route to appropriate matching logic
#         if post.kind == "need":
#             return match_need_with_users_chroma(post)
#         elif post.kind == "offer":
#             return match_offer_with_needs_chroma(post)
#         else:
#             logger.error(f"Unknown post kind: {post.kind}")
#             return {"post_id": post_id, "recommendations": 0, "error": "Unknown post kind", "status_message": False}
            
#     except Exception as e:
#         logger.error(f"Error in run_matching for post {post_id}: {str(e)}")
#         return {"post_id": post_id, "recommendations": 0, "error": str(e), "status_message": False}

# def match_need_with_users_chroma(post):
#     """Match a NEED post with USER PROFILES using Chroma with AI privacy controls"""
#     try:
#         query_vector = np.asarray(post.embedding, dtype="float32")
#         query_vector = query_vector / np.linalg.norm(query_vector)
        
#         # Search similar users using Chroma (now includes AI privacy filtering)
#         similar_users = search_users_chroma(
#             query_embedding=query_vector,
#             exclude_user_id=str(post.owner_id),
#             top_k=post.top_k,
#             threshold=0.4  # Need matching threshold
#         )
        
#         # Create recommendations
#         recommendations_created = 0
#         for i, result in enumerate(similar_users):
#             try:
#                 # Double-check AI matching eligibility (redundant but safe)
#                 if not check_ai_matching_eligibility(result['user_id'], str(post.owner_id)):
#                     logger.info(f"User {result['user_id']} filtered out by AI matching privacy settings")
#                     continue
                
#                 MatchRecommendation.objects.create(
#                     post=post,
#                     candidate_id=result['user_id'],
#                     score=float(result['similarity']),
#                     reason=f"Profile matches your need (similarity: {result['similarity']:.3f})",
#                     meta={
#                         "rank": i + 1,
#                         "match_type": "need_to_user",
#                         "method": "chroma_vector_search_with_privacy",
#                         "user_metadata": result['metadata']
#                     }
#                 )
#                 recommendations_created += 1
                
#             except Exception as e:
#                 logger.warning(f"Error creating recommendation for user {result['user_id']}: {str(e)}")
#                 continue
        
#         logger.info(f"Need post {post.id}: matched with {recommendations_created} users using Chroma with privacy controls")
#         return {
#             "post_id": post.id, 
#             "recommendations": recommendations_created, 
#             "match_type": "need_to_user",
#             "method": "chroma_with_privacy", 
#             "status_message": True
#         }
        
#     except Exception as e:
#         logger.error(f"Error matching need post {post.id} with Chroma: {str(e)}")
#         # Fallback to PostgreSQL-based matching
#         return match_need_with_users_fallback(post)

# def match_offer_with_needs_chroma(post):
#     """Match an OFFER post with existing NEED posts using Chroma (no privacy filtering needed for posts)"""
#     try:
#         query_vector = np.asarray(post.embedding, dtype="float32")
#         query_vector = query_vector / np.linalg.norm(query_vector)
        
#         # Search similar need posts using Chroma
#         similar_needs = search_need_posts_chroma(
#             query_embedding=query_vector,
#             exclude_owner_id=str(post.owner_id),
#             top_k=post.top_k,
#             threshold=0.25  # Offer matching threshold
#         )
        
#         # Create recommendations for need post owners
#         recommendations_created = 0
#         for i, result in enumerate(similar_needs):
#             try:
#                 metadata = result['metadata']
#                 preview = metadata.get('body_preview', 'Need details not available')
#                 need_owner_id = metadata['owner_id']
                
#                 MatchRecommendation.objects.create(
#                     post=post,
#                     candidate_id=need_owner_id,
#                     score=float(result['similarity']),
#                     reason=f"Their need matches your offer: \"{preview}\" (similarity: {result['similarity']:.3f})",
#                     meta={
#                         "rank": i + 1,
#                         "match_type": "offer_to_need",
#                         "method": "chroma_vector_search",
#                         "matched_need_post_id": result['post_id'],
#                         "matched_need_preview": preview
#                     }
#                 )
#                 recommendations_created += 1
                
#             except Exception as e:
#                 logger.warning(f"Error creating recommendation for need {result['post_id']}: {str(e)}")
#                 continue
        
#         logger.info(f"Offer post {post.id}: matched with {recommendations_created} need posts using Chroma")
#         return {
#             "post_id": post.id,
#             "recommendations": recommendations_created,
#             "match_type": "offer_to_need",
#             "method": "chroma"
#         }
        
#     except Exception as e:
#         logger.error(f"Error matching offer post {post.id} with Chroma: {str(e)}")
#         return {"post_id": post.id, "recommendations": 0, "error": str(e)}

# def match_need_with_users_fallback(post):
#     """Fallback matching using PostgreSQL when Chroma fails - with AI privacy controls"""
#     try:
#         from .models import ProfileEmbedding
#         from clubs.models import Member
        
#         post_vector = np.asarray(post.embedding, dtype="float32")
#         post_vector = post_vector / np.linalg.norm(post_vector)
        
#         # Get all user embeddings except post owner
#         embeddings = ProfileEmbedding.objects.exclude(user_id=post.owner_id)
        
#         similarities = []
#         minimum_threshold = 0.35
        
#         for pe in embeddings:
#             # Check AI matching eligibility first
#             if not check_ai_matching_eligibility(str(pe.user_id), str(post.owner_id)):
#                 continue
            
#             user_vector = np.asarray(pe.vector, dtype="float32")
#             user_vector = user_vector / np.linalg.norm(user_vector)
            
#             similarity = np.dot(post_vector, user_vector)
            
#             if similarity >= minimum_threshold:
#                 similarities.append((similarity, pe.user_id))
        
#         # Sort and create recommendations
#         similarities.sort(reverse=True, key=lambda x: x[0])
        
#         for i, (score, user_id) in enumerate(similarities[:post.top_k]):
#             MatchRecommendation.objects.create(
#                 post=post,
#                 candidate_id=user_id,
#                 score=float(score),
#                 reason=f"Profile matches your need (similarity: {score:.3f})",
#                 meta={
#                     "rank": i + 1,
#                     "match_type": "need_to_user",
#                     "method": "postgresql_fallback_with_privacy"
#                 }
#             )
        
#         created_count = min(len(similarities), post.top_k)
#         logger.info(f"Fallback matching: Need post {post.id} matched with {created_count} users (with privacy controls)")
#         return {
#             "post_id": post.id,
#             "recommendations": created_count,
#             "match_type": "need_to_user",
#             "method": "postgresql_fallback_with_privacy",
#             "status_message": True
#         }
        
#     except Exception as e:
#         logger.error(f"Error in fallback matching: {str(e)}")
#         raise

# # Management tasks
# @shared_task
# def migrate_to_chroma():
#     """Migration task to move data from FAISS to Chroma"""
#     from .services import migrate_faiss_to_chroma
    
#     try:
#         result = migrate_faiss_to_chroma()
#         logger.info(f"Migration to Chroma completed: {result}")
#         return result
#     except Exception as e:
#         logger.error(f"Migration to Chroma failed: {e}")
#         raise

# @shared_task
# def chroma_health_check_task():
#     """Health check task for Chroma database"""
#     from .services import chroma_health_check
    
#     try:
#         health = chroma_health_check()
#         logger.info(f"Chroma health check: {health}")
#         return health
#     except Exception as e:
#         logger.error(f"Chroma health check failed: {e}")
#         return {'status': 'error', 'error': str(e)}

# # Cleanup tasks
# @shared_task
# def cleanup_deleted_users_from_chroma():
#     """Remove deleted users from Chroma"""
#     from .services import user_profile_manager
#     from users.models import UserDetails
    
#     try:
#         # This would require implementing a way to get all user IDs from Chroma
#         # and comparing with existing users in PostgreSQL
#         active_user_ids = set(UserDetails.objects.values_list('id', flat=True).iterator())
        
#         # Implementation would depend on Chroma's API for listing all documents
#         # This is a placeholder for the concept
        
#         logger.info("Cleanup task completed")
#         return {"status": "completed", "status_message":True}
        
#     except Exception as e:
#         logger.error(f"Cleanup task failed: {e}")
#         return {"status": "error", "error": str(e), "status_message": False}