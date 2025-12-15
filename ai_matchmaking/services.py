# import chromadb
# from chromadb.config import Settings
from django.utils import timezone
import logging
import numpy as np
from django.conf import settings
from users.models import UserDetails, UserProfile
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any
from openai import OpenAI
import re
import faiss
import  os
from .models import ProfileEmbedding, MatchPost, FaissIndexMeta
import base64
import json
import os
import logging
import numpy as np
from google.oauth2.service_account import Credentials
from google.cloud import translate_v2 as translate
from django.conf import settings
from users.models import UserDetails, UserProfile
import re

client = OpenAI(api_key=settings.OPENAI_API_KEY)
logger = logging.getLogger(__name__)

# Initialize OpenAI client

# Lazy singletons
_EMBEDDER = None
_NLP = None

def embedder():
    global _EMBEDDER
    if _EMBEDDER is None:
        # Using a more robust model for better semantic understanding
        try:
            _EMBEDDER = SentenceTransformer("all-MiniLM-L6-v2")
        except Exception as e:
            logger.warning(f"Failed to load sentence transformer: {e}")
            # Fallback to basic model
            _EMBEDDER = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _EMBEDDER


# Initialize Google Translate client as a singleton
_GOOGLE_TRANSLATE_CLIENT = None

def get_google_translate_client():
    """Get or create Google Translate client singleton"""
    global _GOOGLE_TRANSLATE_CLIENT
    if _GOOGLE_TRANSLATE_CLIENT is None:
        try:
            b64 = os.getenv("GOOGLE_SERVICE_ACCOUNT_B64")
            if not b64:
                logger.error("GOOGLE_SERVICE_ACCOUNT_B64 not found in environment variables")
                return None
            
            service_json = base64.b64decode(b64).decode()
            service_info = json.loads(service_json)
            credentials = Credentials.from_service_account_info(service_info)
            _GOOGLE_TRANSLATE_CLIENT = translate.Client(credentials=credentials)
            logger.info("Google Translate client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Google Translate client: {e}")
            return None
    
    return _GOOGLE_TRANSLATE_CLIENT


def detect_language(text: str) -> str:
    """
    Detect language using Google Translate API.
    Returns 'English' or 'Dutch' (fallback 'English').
    """
    if not text or not text.strip():
        logger.warning("Empty text provided for language detection, defaulting to English")
        return "English"
    
    try:
        client = get_google_translate_client()
        if not client:
            logger.error("Google Translate client not available, defaulting to English")
            return "English"
        
        # Google Translate's detect_language method
        result = client.detect_language(text)
        detected_lang = result.get('language', 'en')
        confidence = result.get('confidence', 0)
        
        logger.info(f"Google detected language: {detected_lang} (confidence: {confidence:.2f}) for text: '{text[:50]}...'")
        
        # Map language codes to our expected values
        if detected_lang == 'nl':  # Dutch language code
            return "Dutch"
        elif detected_lang == 'en':  # English language code
            return "English"
        else:
            # For other languages, default to English
            logger.warning(f"Unexpected language detected: {detected_lang}, defaulting to English")
            return "English"
            
    except Exception as e:
        logger.error(f"Error in Google language detection: {e}, defaulting to English")
        # Fallback to simple heuristics if API fails
        dutch_words = ['ik', 'ben', 'het', 'een', 'van', 'de', 'en', 'ook', 'voor', 'met', 'zijn', 'heeft']
        text_lower = text.lower()
        dutch_count = sum(1 for word in dutch_words if f' {word} ' in f' {text_lower} ' or text_lower.startswith(f'{word} ') or text_lower.endswith(f' {word}'))
        
        if dutch_count >= 2:
            logger.info(f"Fallback: Detected Dutch via heuristics ({dutch_count} Dutch words found)")
            return "Dutch"
        return "English"


def translate_text(text: str, target_language: str) -> str:
    """
    Translate text using Google Translate API.
    target_language should be 'English' or 'Dutch'.
    Returns translated text or original on error.
    """
    if not text or not text.strip():
        return text
    
    try:
        client = get_google_translate_client()
        if not client:
            logger.error("Google Translate client not available, returning original text")
            return text
        
        # First detect the current language
        current_lang = detect_language(text)
        
        # Don't translate if already in target language
        if current_lang == target_language:
            logger.info(f"Text already in {target_language}, no translation needed")
            return text
        
        # Map our language names to Google's language codes
        target_code = 'en' if target_language == 'English' else 'nl'
        
        logger.info(f"Translating from {current_lang} to {target_language} (code: {target_code}): '{text[:50]}...'")
        
        # Perform translation
        result = client.translate(text, target_language=target_code)
        translated_text = result.get('translatedText', text)
        
        # Log the translation
        logger.info(f"Translation successful: '{text[:50]}...' -> '{translated_text[:50]}...'")
        
        # Validate translation actually happened
        if translated_text == text:
            logger.warning(f"Translation returned same text! Text might already be in {target_language}")
        
        return translated_text
        
    except Exception as e:
        logger.error(f"Error in Google translation: {e}. Returning original text.")
        return text


def translate_to_english(text: str) -> str:
    """
    Convenience function to translate any text to English.
    Automatically detects source language.
    FIXED: Properly handles the translation result.
    """
    if not text or not text.strip():
        return text
    
    try:
        client = get_google_translate_client()
        if not client:
            logger.error("Google Translate client not available")
            return text
        
        # CRITICAL FIX: Check if already English first to avoid unnecessary API calls
        detected = client.detect_language(text)
        detected_lang = detected.get('language', 'en')
        confidence = detected.get('confidence', 0)
        
        logger.info(f"Detected language: {detected_lang} (confidence: {confidence:.2f})")
        
        # If already English with high confidence, skip translation
        if detected_lang == 'en' and confidence > 0.5:
            logger.info(f"Text already in English, skipping translation")
            return text
        
        # Translate to English
        result = client.translate(text, target_language='en')
        translated = result.get('translatedText', text)
        
        if translated != text:
            logger.info(f"✓ Translated to English: '{text[:50]}...' -> '{translated[:50]}...'")
        else:
            logger.warning(f"Translation returned same text (might already be English)")
        
        return translated
        
    except Exception as e:
        logger.error(f"Error translating to English: {e}", exc_info=True)
        return text


def build_profile_text(user: UserDetails) -> str:
    """
    Build profile text with Google Translate API for Dutch content translation
    and LLM enrichment for better semantic matching.
    """
    chunks = []
    logger.info(f"Building profile text for user {user.id} - {user.full_name}")
    
    try:
        # Always include full name
        if user.full_name and user.full_name.strip():
            chunks.append(f"Name: {user.full_name}")
        else:
            chunks.append("Name: Unknown")
        
        try:
            profile = user.profile
            
            # Process job title - translate if Dutch, then enrich
            if profile.job_title and profile.job_title.strip():
                job_title = profile.job_title.strip()
                logger.debug(f"Processing job_title for user {user.id}: '{job_title}'")
                
                # Translate to English if needed
                translated_title = translate_to_english(job_title)
                
                if translated_title != job_title:
                    logger.info(f"Job title translated: '{job_title}' -> '{translated_title}'")
                
                # Add original/translated title
                chunks.append(f"Job title: {translated_title}")
                
                # ✅ NEW: Enrich title and add as separate semantic context
                try:
                    enriched_title = enrich_profile_with_synonyms(translated_title, "")
                    if enriched_title:
                        chunks.append(f"Related roles: {enriched_title}")
                        logger.info(f"Added enriched title synonyms for user {user.id}")
                except Exception as e:
                    logger.warning(f"Failed to enrich title for user {user.id}: {e}")
            else:
                chunks.append("Job title: None")
 
            # Process job description - translate if Dutch, then enrich
            if profile.job_description and profile.job_description.strip():
                job_description = profile.job_description.strip()
                logger.debug(f"Processing job_description for user {user.id}: '{job_description[:100]}...'")
                
                # Translate to English if needed
                translated_desc = translate_to_english(job_description)
                
                if translated_desc != job_description:
                    logger.info(f"Job description translated: '{job_description[:50]}...' -> '{translated_desc[:50]}...'")
                
                # Add original/translated description
                chunks.append(f"Job description: {translated_desc}")
                
                # ✅ NEW: Enrich description and add as separate semantic context
                try:
                    enriched_keywords = enrich_profile_with_synonyms("", translated_desc)
                    if enriched_keywords:
                        chunks.append(f"Skills and expertise: {enriched_keywords}")
                        logger.info(f"Added enriched description keywords for user {user.id}")
                except Exception as e:
                    logger.warning(f"Failed to enrich description for user {user.id}: {e}")
            else:
                chunks.append("Job description: None")
                
        except UserProfile.DoesNotExist:
            logger.info(f"No profile found for user {user.id}")
            chunks.append("Professional seeking opportunities")
            
    except Exception as e:
        logger.error(f"Error building profile text for user {user.id}: {e}", exc_info=True)
    
    # Create base text
    raw_text = " | ".join(chunks) if chunks else f"User {user.full_name or 'Unknown'}"
    
    # Normalize
    normalized = normalize_text(raw_text)
    
    # Ensure meaningful content
    if not normalized or len(normalized) < 3:
        fallback = f"professional user {user.full_name or 'seeking opportunities'}"
        normalized = normalize_text(fallback)
    
    logger.info(f"Final profile text for user {user.id} (length: {len(normalized)}): '{normalized[:150]}...'")
    return normalized


def enrich_query_with_llm(query: str) -> str:
    """Enrich the user query by expanding with synonyms or related concepts using OpenAI."""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are an expert at enriching user queries for semantic matching. Expand and enrich the query to improve matching accuracy. Respond only with the enriched query."},
                {"role": "user", "content": query}
            ],
            max_tokens=100,
            temperature=0.7,
            n=1
        )
        enriched_query = response.choices[0].message.content.strip()

        return enriched_query
    except Exception as e:
        logger.error(f"Error enriching query: {e}")
        return query  # Fallback to the original query if LLM call fails

def enrich_profile_with_synonyms(job_title: str, job_description: str) -> str:
    """Enrich job title and description by generating synonyms using OpenAI."""
    try:
        enriched_parts = []
        
        # Enrich the job title with synonyms (only if provided)
        if job_title and job_title.strip():
            title_response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system", 
                        "content": (
                            "You are a professional job title synonym generator. "
                            "Generate ONLY 3-5 alternative job titles or related roles. "
                            "Return ONLY the comma-separated titles, nothing else. "
                            "Do NOT include the original title. "
                            "Do NOT add explanations, questions, or extra text."
                        )
                    },
                    {
                        "role": "user", 
                        "content": f"{job_title}"
                    }
                ],
                max_tokens=50,
                temperature=0.5,  # Lower temperature for more focused output
                n=1
            )
            enriched_title = title_response.choices[0].message.content.strip()
            if validate_enrichment_output(enriched_title, max_words=20):
                enriched_parts.append(enriched_title)
                logger.info(f"✓ Enriched title: '{enriched_title}'")
            else:
                logger.warning(f"✗ Invalid title enrichment, skipping: '{enriched_title}'")
            
            # Validate the response - ensure it's actually synonyms
            # if enriched_title and not any(phrase in enriched_title.lower() for phrase in [
            #     'please', 'provide', 'generate', 'here are', 'would you', 'can i', 
            #     'seems', 'missing', 'assist', '?', 'bio', 'profile'
            # ]):
            #     enriched_parts.append(enriched_title)
            #     logger.info(f"✓ Enriched title: '{job_title}' -> '{enriched_title}'")
            # else:
            #     logger.warning(f"✗ Invalid title enrichment output: '{enriched_title}', skipping")

        # Enrich the job description with related terms (only if provided)
        if job_description and job_description.strip():
            description_response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system", 
                        "content": (
                            "You are a professional skills extractor. "
                            "Extract and generate 5-8 relevant technical skills, tools, or keywords from the job description. "
                            "Return ONLY comma-separated keywords. "
                            "Focus on: technologies, programming languages, frameworks, methodologies, tools. "
                            "Do NOT add explanations, questions, or extra text. "
                            "Do NOT repeat the job description."
                        )
                    },
                    {
                        "role": "user", 
                        "content": f"{job_description[:300]}"  # Limit to first 300 chars
                    }
                ],
                max_tokens=80,
                temperature=0.5,
                n=1
            )
            enriched_description = description_response.choices[0].message.content.strip()
            
            # Validate the response
            if enriched_description and not any(phrase in enriched_description.lower() for phrase in [
                'please', 'provide', 'generate', 'here are', 'would you', 'can i',
                'seems', 'missing', 'assist', '?', 'based on', 'description'
            ]):
                enriched_parts.append(enriched_description)
                logger.info(f"✓ Enriched description keywords: '{enriched_description}'")
            else:
                logger.warning(f"✗ Invalid description enrichment output: '{enriched_description}', skipping")

        # Return enriched profile text
        result = " ".join(enriched_parts)
        return result if result else ""
        
    except Exception as e:
        logger.error(f"Error enriching profile: {e}", exc_info=True)
        return ""
def validate_enrichment_output(text: str, max_words: int = 30) -> bool:
    """
    Validate that enrichment output is actually useful keywords/synonyms
    and not LLM confusion or system prompt leakage.
    """
    if not text or not text.strip():
        return False
    
    # Check for problematic phrases that indicate LLM confusion
    problem_phrases = [
        'please', 'provide', 'generate', 'here are', 'would you', 'can i',
        'seems', 'missing', 'assist', 'profile', 'bio', 'based on',
        'description:', 'keywords:', 'synonyms:', 'related:', 'example',
        'following', 'could be', 'might be', 'such as'
    ]
    
    text_lower = text.lower()
    for phrase in problem_phrases:
        if phrase in text_lower:
            logger.warning(f"Enrichment output contains problematic phrase: '{phrase}'")
            return False
    
    # Check for excessive length (likely conversational response)
    word_count = len(text.split())
    if word_count > max_words:
        logger.warning(f"Enrichment output too long: {word_count} words")
        return False
    
    # Check for question marks (indicates LLM asking questions)
    if '?' in text:
        logger.warning("Enrichment output contains question mark")
        return False
    
    return True

def normalize_text(text: str) -> str:
    """Enhanced text normalization with compound word handling, deduplication, and number preservation"""
    if not text or not text.strip():
        return ""
    
    try:
        # Convert to lowercase
        text = text.lower().strip()

        # Add compound word splitting
        compound_terms = [
            "engineer", "developer", "designer", "manager", "specialist", "consultant", 
            "administrator", "scientist", "writer", "director", "analyst", "marketer", 
            "strategist", "architect", "trainer", "technician", "producer", "creator",
            "planner", "stylist", "cake", "shop", "owner", "editor"
        ]

        text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
        text = re.sub(r'([a-zA-Z]+)(' + '|'.join(compound_terms) + r')', r'\1 \2', text)
        
        # ✅ IMPROVED: Preserve numbers with + signs (e.g., "10+", "3+")
        # Replace patterns like "10+" with "10plus" temporarily
        text = re.sub(r'(\d+)\+', r'\1plus', text)
        
        # Remove punctuation except spaces, alphanumeric, and plus signs
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Restore "plus" patterns
        text = re.sub(r'(\d+)plus', r'\1plus', text)
        
        # Replace multiple spaces with a single space
        text = re.sub(r'\s+', ' ', text)
        
        # Stop words removal (but keep meaningful ones for technical context)
        stop_words = {
            'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from',
            'has', 'he', 'in', 'is', 'it', 'its', 'of', 'on', 'that', 'the',
            'to', 'will', 'i', 'me', 'my', 'we', 'us', 'our',
            'you', 'your', 'they', 'them', 'their', 'this', 'these', 'those'
            # ✅ Removed 'with' and 'was' as they can be meaningful in technical contexts
        }
        
        # Split into words and filter out stop words
        words = [word for word in text.split() if word not in stop_words and len(word) > 1]

        # Deduplicate while preserving order (case-insensitive)
        seen = set()
        deduplicated_words = []
        for word in words:
            word_lower = word.lower()
            if word_lower not in seen:
                seen.add(word_lower)
                deduplicated_words.append(word)

        # Join back into a single string
        result = " ".join(deduplicated_words)
        return result if result else text.lower()

    except Exception as e:
        logger.warning(f"Error in text normalization: {e}")
        return text.lower().strip() if text else ""


def embed_text(text: str) -> np.ndarray:
    """Enhanced text embedding with validation"""
    if not text or not text.strip():
        logger.warning("Empty text provided for embedding. Using default embedding.")
        text = "No content provided"
    
    try:
        # Log what we're embedding
        logger.debug(f"Creating embedding for text (length {len(text)}): '{text[:100]}...'")
        
        # Get embedding
        embeddings = embedder().encode([text], normalize_embeddings=True)
        vec = embeddings.astype("float32")[0]
        
        # Validate the embedding
        if np.any(np.isnan(vec)) or np.any(np.isinf(vec)):
            logger.error(f"Invalid embedding generated for text: {text[:50]}...")
            vec = np.random.normal(0, 0.1, 384).astype("float32")
            vec = vec / np.linalg.norm(vec)
        
        # Ensure proper normalization
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        else:
            logger.warning("Embedding norm is zero. Using fallback random vector.")
            vec = np.random.normal(0, 0.1, 384).astype("float32")
            vec = vec / np.linalg.norm(vec)
        
        logger.debug(f"Successfully created embedding with shape {vec.shape} and norm {np.linalg.norm(vec):.4f}")
        return vec
        
    except Exception as e:
        logger.error(f"Error generating embedding: {e}", exc_info=True)
        vec = np.random.normal(0, 0.1, 384).astype("float32")
        return vec / np.linalg.norm(vec)


def check_ai_matching_eligibility(candidate_user_id: str, post_owner_id: str) -> bool:
    """
    Check if a candidate user should be recommended based on their ai_matching_enabled setting
    Returns True if eligible, False if should be filtered out
    """
    from clubs.models import Member
    
    try:
        candidate = UserDetails.objects.select_related('profile').get(id=candidate_user_id)
        
        # Get AI matching preference (default to 'all' if no profile exists)
        ai_matching_enabled = 'all'  # default
        if hasattr(candidate, 'profile') and candidate.profile:
            ai_matching_enabled = candidate.profile.ai_matching_enabled
        
        # Handle different privacy settings
        if ai_matching_enabled == 'nobody':
            # User doesn't want to be recommended to anyone
            logger.info(f"User {candidate_user_id} has AI matching disabled ('nobody')")
            return False
            
        elif ai_matching_enabled == 'shared_club':
            # Only recommend if they share at least one club
            candidate_clubs = set(
                Member.objects.filter(
                    user_id=candidate_user_id,
                    status='approved'
                ).values_list('club_id', flat=True)
            )
            
            post_owner_clubs = set(
                Member.objects.filter(
                    user_id=post_owner_id,
                    status='approved'
                ).values_list('club_id', flat=True)
            )
            
            # Check if they share at least one club
            has_shared_clubs = bool(candidate_clubs.intersection(post_owner_clubs))
            logger.info(f"User {candidate_user_id} requires shared clubs: {has_shared_clubs}")
            return has_shared_clubs
            
        elif ai_matching_enabled == 'all':
            # User wants to be recommended to everyone
            return True
            
        else:
            # Unknown setting, default to allowing recommendation
            logger.warning(f"Unknown ai_matching_enabled value: {ai_matching_enabled} for user {candidate_user_id}")
            return True
            
    except UserDetails.DoesNotExist:
        logger.error(f"Candidate user {candidate_user_id} not found")
        return False
    except Exception as e:
        logger.error(f"Error checking AI matching eligibility for user {candidate_user_id}: {e}")
        return True  # Default to allowing recommendation on error

# AI Response Generation Functions
def generate_matchmaking_response(
    post_body: str, 
    candidates: List[Dict[str, Any]], 
    post_kind: str = "need",tone_prompt: str = None
) -> str:
    """
    Generate natural language response for matchmaking results using OpenAI GPT-4o-mini
    
    Args:
        post_body: The original post content
        candidates: List of matched candidates with their details
        post_kind: Type of post ("need" or "offer")
    
    Returns:
        Natural language response string
    """
    try:
        # Prepare candidate information for the prompt
        candidate_info = []
        job_titles = []
        
        for i, candidate in enumerate(candidates, 1):
            candidate_data = candidate.get('candidate', {})
            job_title = candidate_data.get('job_title', 'Professional')
            full_name = candidate_data.get('full_name', 'Someone')
            shared_clubs = candidate_data.get('shared_clubs_message', 'no common clubs')
            
            candidate_info.append({
                'name': full_name,
                'job_title': job_title,
                'shared_clubs': shared_clubs,
                'score': candidate.get('score', 0)
            })
            
            if job_title and job_title != 'Professional':
                job_titles.append(job_title)
        
        # Extract key topics from the original post
        key_topics = extract_key_topics(post_body)
        
        # Create the prompt
        system_prompt = """You are an AI assistant for a professional networking platform that helps
          people find matches for their needs and offers.

Guidelines:
1. Always mention the exact number of matches found
2. For zero matches, be supportive and suggest they might try again later or broaden their search
3. For matches, briefly mention what kind of help they might provide based on job titles or the nature of the request
4. Keep responses concise (1-2 sentences maximum)
5. Don't mention specific names or personal details
6. Focus on the value and potential of the connections
7. Try to relate the help to the original request topic

Response patterns:
- 0 matches: "We weren't able to find anyone who matches your request for [topic] right now. You might want to try again later or consider broadening your search criteria."
- 1 match: "Great news! I found 1 person who could support you with [topic-related help]. They may be a valuable contact for your current needs."
- Multiple matches: "Great news! I found X people who might be able to assist you with [topic-related help]. These connections could provide meaningful support, and you can reach out to them as per your requirements."
"""

        user_prompt = f"""
Original request: "{post_body}"

Number of matches found: {len(candidates)}

Key topics from request: {key_topics}

Most common job titles among matches: {list(set(job_titles))[:3]}

Generate a natural, professional response about these matchmaking results.
 The response should be encouraging and mention what kind of help these people might provide 
 based on their job titles and the original request topic.
"""

        # Log the prompts to check the content being sent to GPT-4
        logger.debug(f"System prompt: {system_prompt}")
        logger.debug(f"User prompt: {user_prompt}")
        if tone_prompt:
            tone_prompt = tone_prompt.strip()
            if len(tone_prompt) > 2000:
                tone_prompt = tone_prompt[:2000]

        if tone_prompt:
            system_prompt = system_prompt + "\n\nClub tone instructions (follow these instruction exactly):\n" + tone_prompt

        # Call OpenAI API
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": user_prompt}],
            max_tokens=150,
            temperature=0.7,
            top_p=0.9
        )
        
        ai_response = response.choices[0].message.content.strip()

        # Log the raw response from the API
        logger.debug(f"Raw OpenAI response: {ai_response}")

        # Determine if the response came from LLM or fallback
        if "Great news!" in ai_response and "person" in ai_response:
            logger.info("Response is fallback text.")
        else:
            logger.info("Response generated by LLM.")

        # Fallback validation - ensure response mentions count
        if len(candidates) > 0 and str(len(candidates)) not in ai_response:
            if len(candidates) == 1:
                ai_response = f"Great news! I found 1 person who might be able to help with your request. {ai_response}"
            else:
                ai_response = f"Great news! I found {len(candidates)} people who might be able to help with your request. {ai_response}"
        
        logger.info(f"Generated AI response for {len(candidates)} matches: {ai_response}")
        return ai_response
        
    except Exception as e:
        logger.error(f"Error generating AI response via OpenAI: {str(e)}", exc_info=True)
        
        # Fallback responses based on key topics or job titles
        try:
            topic_hint = ""
            if candidates and len(candidates) > 0:
                # Try to extract what kind of help based on job titles
                job_titles = [c.get('candidate', {}).get('job_title', '') for c in candidates]
                unique_titles = list(set([j for j in job_titles if j and j != 'Professional']))
                
                if unique_titles:
                    if 'driver' in ' '.join(unique_titles).lower():
                        topic_hint = " with driving-related tasks"
                    elif 'developer' in ' '.join(unique_titles).lower() or 'engineer' in ' '.join(unique_titles).lower():
                        topic_hint = " with technical tasks"
                    elif 'designer' in ' '.join(unique_titles).lower():
                        topic_hint = " with design work"
                    else:
                        topic_hint = f" with {unique_titles[0].lower()}-related tasks"
            
            # Fallback responses with topic hints
            if len(candidates) == 0:
                return "We weren't able to find any matches for your request right now. You might want to try again later or consider broadening your search criteria."
            elif len(candidates) == 1:
                return f"Great news! I found 1 person who might be able to help you{topic_hint}!"
            else:
                return f"Great news! I found {len(candidates)} people who might be able to help you{topic_hint}!"
                
        except:
            # Ultimate fallback
            if len(candidates) == 0:
                return "We weren't able to find any matches for your request right now. You might want to try again later or consider broadening your search criteria."
            elif len(candidates) == 1:
                return "Great news! I found 1 person who might be able to help with your request!"
            else:
                return f"Great news! I found {len(candidates)} people who might be able to help with your request!"



def generate_offer_matchmaking_response(
    post_body: str, 
    matched_needs: List[Dict[str, Any]]
) -> str:
    """
    Generate response for offer posts matched with need posts
    
    Args:
        post_body: The original offer post content
        matched_needs: List of matched need posts with owner details
    
    Returns:
        Natural language response string
    """
    try:
        system_prompt = """You are an AI assistant for a professional networking platform. Generate responses for when someone's offer has been matched with people who have needs. Be encouraging and professional.

Guidelines:
1. Mention the exact number of people who need their help
2. Be positive about their ability to help others
3. Keep it concise and friendly (1-2 sentences)
4. Focus on the value they can provide
5. Don't mention specific personal details
6. Use encouraging language like "Great news!" or "Excellent!"
"""

        user_prompt = f"""
Original offer: "{post_body}"

Number of people who need this help: {len(matched_needs)}

Generate a natural response about how many people could benefit from this offer.
"""

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            max_tokens=150,
            temperature=0.7,
            top_p=0.9
        )
        
        return response.choices[0].message.content.strip()
        
    except Exception as e:
        logger.error(f"Error generating offer AI response: {str(e)}")
        
        if len(matched_needs) == 0:
            return "No one currently needs this type of help, but your offer is valuable and someone might need it soon!"
        elif len(matched_needs) == 1:
            return "Great news! I found 1 person who could really benefit from your offer."
        else:
            return f"Excellent! I found {len(matched_needs)} people who could benefit from what you're offering."

def extract_key_topics(post_body: str) -> List[str]:
    """
    Extract key topics/skills from post body using simple keyword extraction
    """
    try:
        if not post_body:
            return []
        
        # Simple approach: extract meaningful words
        text = post_body.lower()
        
        # Remove punctuation and split
        text = re.sub(r'[^\w\s]', ' ', text)
        words = text.split()
        
        # Filter out common stop words and short words
        stop_words = {
            'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from',
            'has', 'he', 'in', 'is', 'it', 'its', 'of', 'on', 'that', 'the',
            'to', 'was', 'will', 'with', 'i', 'me', 'my', 'we', 'us', 'our',
            'you', 'your', 'they', 'them', 'their', 'this', 'these', 'those',
            'can', 'could', 'would', 'should', 'need', 'want', 'help', 'get'
        }
        
        topics = []
        for word in words:
            if (len(word) > 2 and 
                word not in stop_words and
                not word.isdigit()):
                topics.append(word)
        
        # Remove duplicates and return top 5
        return list(set(topics))[:5]
        
    except Exception as e:
        logger.warning(f"Error extracting topics: {e}")
        return []

INDEX_DIR = os.path.join(settings.MEDIA_ROOT, "ai_indexes")
os.makedirs(INDEX_DIR, exist_ok=True)

def _faiss_index_path():
    return os.path.join(INDEX_DIR, "user_profiles.index")

def build_faiss_index_for_users():
    """Rebuild FAISS index from all ProfileEmbedding rows"""
    all_embeddings = ProfileEmbedding.objects.all()
    if not all_embeddings.exists():
        logger.warning("No embeddings found for FAISS index build")
        return None

    dim = all_embeddings.first().dim
    index = faiss.IndexFlatIP(dim)

    vectors, id_map = [], []
    for pe in all_embeddings:
        vec = np.asarray(pe.vector, dtype="float32")
        vec = vec / np.linalg.norm(vec)
        vectors.append(vec)
        id_map.append(str(pe.user_id))

    vectors = np.stack(vectors)
    index.add(vectors)

    index_path = _faiss_index_path()
    faiss.write_index(index, index_path)

    FaissIndexMeta.objects.update_or_create(
        index_path=index_path,
        defaults={
            "dim": dim,
            "id_map": id_map,
            "ntotal": index.ntotal,
            "updated_at": timezone.now()
        }
    )
    logger.info(f"FAISS index rebuilt with {index.ntotal} vectors")
    return index

def load_faiss_index():
    """Load FAISS index from disk"""
    index_path = _faiss_index_path()
    if not os.path.exists(index_path):
        return build_faiss_index_for_users()
    return faiss.read_index(index_path)

def search_users_faiss(query_embedding, exclude_user_id=None, top_k=20, threshold=0.35):
    """Search similar users via FAISS"""
    index = load_faiss_index()
    if not index:
        return []

    # Load metadata
    try:
        meta = FaissIndexMeta.objects.get(index_path=_faiss_index_path())
        id_map = meta.id_map
    except FaissIndexMeta.DoesNotExist:
        logger.error("FAISS metadata missing")
        return []

    query = np.asarray([query_embedding], dtype="float32")
    scores, idxs = index.search(query, top_k * 3)  # oversample for filtering
    scores, idxs = scores[0], idxs[0]

    results = []
    for score, idx in zip(scores, idxs):
        if idx < 0 or idx >= len(id_map):
            continue
        user_id = id_map[idx]
        if exclude_user_id and user_id == exclude_user_id:
            continue
        if score >= threshold:
            results.append({"user_id": user_id, "similarity": float(score)})
        if len(results) >= top_k:
            break
    return results

def search_need_posts_faiss(query_embedding, exclude_owner_id, top_k=20, threshold=0.25):
    """Search NEED posts directly from Postgres embeddings"""
    posts = MatchPost.objects.filter(kind="need").exclude(owner_id=exclude_owner_id)
    results = []
    for post in posts:
        if not post.embedding:
            continue
        vec = np.asarray(post.embedding, dtype="float32")
        vec = vec / np.linalg.norm(vec)
        sim = float(np.dot(query_embedding, vec))
        if sim >= threshold:
            results.append({
                "post_id": str(post.id),
                "similarity": sim,
                "metadata": {
                    "owner_id": str(post.owner_id),
                    "body_preview": post.body[:100]
                }
            })
    results.sort(key=lambda r: r["similarity"], reverse=True)
    return results[:top_k]


# Chroma client singleton
# _CHROMA_CLIENT = None

# VERSION 1: Local dev (SQLite / PersistentClient)
# def get_chroma_client():
#     """Get or create Chroma client (SQLite local)"""
#     global _CHROMA_CLIENT
#     if _CHROMA_CLIENT is None:
#         _CHROMA_CLIENT = chromadb.PersistentClient(
#             path=settings.CHROMA_DB_PATH,
#             settings=Settings(
#                 anonymized_telemetry=False,  # Disable telemetry
#                 allow_reset=True
#             )
#         )
#     return _CHROMA_CLIENT

# VERSION 2: Dev server (Postgres / HttpClient)
# Uncomment this block on RHEL server and comment out the one above

# def get_chroma_client():
#     """Get or create Chroma client (Postgres via HttpClient)"""
#     global _CHROMA_CLIENT
#     if _CHROMA_CLIENT is None:
#         _CHROMA_CLIENT = chromadb.Client(
#             settings=Settings(
#                 chroma_api_impl="chromadb.api.fastapi.FastAPI",
#                 chroma_server_host="localhost",   # or "chroma-server" if Django runs in Docker
#                 chroma_server_http_port=8000,
#                 anonymized_telemetry=False
#             )
#         )
#     return _CHROMA_CLIENT

# def get_or_create_collection(collection_name: str, embedding_function=None):
#     """Get or create a Chroma collection"""
#     client = get_chroma_client()
    
#     try:
#         return client.get_collection(
#             name=collection_name,
#             embedding_function=embedding_function
#         )
#     except (ValueError, chromadb.errors.NotFoundError):
#         # create if missing
#         return client.create_collection(
#             name=collection_name,
#             embedding_function=embedding_function,
#             metadata={"hnsw:space": "cosine"}
#         )

# Vector storage operations for user profiles
# class ChromaUserProfileManager:
    
#     def __init__(self):
#         self.collection = get_or_create_collection(
#             settings.CHROMA_COLLECTIONS['user_profiles']
#         )
    
#     def upsert_user_embedding(self, user_id: str, embedding: np.ndarray, metadata: dict):
#         """Store or update user embedding"""
#         try:
#             self.collection.upsert(
#                 ids=[user_id],
#                 embeddings=[embedding.tolist()],
#                 metadatas=[metadata]
#             )
#             logger.info(f"Stored embedding for user {user_id} in Chroma")
#         except Exception as e:
#             logger.error(f"Error storing user embedding in Chroma: {e}")
#             raise
    
#     def search_similar_users(self, query_embedding: np.ndarray, top_k: int = 20, exclude_user_id: str = None):
#         """Find similar users using vector search"""
#         try:
#             # Chroma handles the FAISS search internally
#             results = self.collection.query(
#                 query_embeddings=[query_embedding.tolist()],
#                 n_results=top_k + (1 if exclude_user_id else 0),  # Get extra in case we need to exclude
#                 include=['distances', 'metadatas']
#             )
            
#             # Filter out excluded user if needed
#             filtered_results = {
#                 'ids': [],
#                 'distances': [],
#                 'metadatas': []
#             }
            
#             for i, user_id in enumerate(results['ids'][0]):
#                 if exclude_user_id and user_id == exclude_user_id:
#                     continue
                
#                 # Convert distance to similarity (Chroma returns distances, we want similarities)
#                 distance = results['distances'][0][i]
#                 similarity = 1.0 - distance  # Convert L2 distance to similarity
                
#                 filtered_results['ids'].append(user_id)
#                 filtered_results['distances'].append(similarity)
#                 filtered_results['metadatas'].append(results['metadatas'][0][i])
                
#                 if len(filtered_results['ids']) >= top_k:
#                     break
            
#             return filtered_results
            
#         except Exception as e:
#             logger.error(f"Error searching users in Chroma: {e}")
#             raise
    
#     def delete_user(self, user_id: str):
#         """Remove user from vector database"""
#         try:
#             self.collection.delete(ids=[user_id])
#             logger.info(f"Deleted user {user_id} from Chroma")
#         except Exception as e:
#             logger.error(f"Error deleting user from Chroma: {e}")
    
#     def get_collection_stats(self):
#         """Get statistics about the collection"""
#         try:
#             return {
#                 'count': self.collection.count(),
#                 'collection_name': self.collection.name
#             }
#         except Exception as e:
#             logger.error(f"Error getting Chroma stats: {e}")
#             return {'count': 0, 'error': str(e)}

# # Vector storage operations for match posts
# class ChromaMatchPostManager:
    
#     def __init__(self):
#         self.collection = get_or_create_collection(
#             settings.CHROMA_COLLECTIONS['match_posts']
#         )
    
#     def store_post_embedding(self, post_id: str, embedding: np.ndarray, metadata: dict):
#         """Store post embedding"""
#         try:
#             self.collection.upsert(
#                 ids=[post_id],
#                 embeddings=[embedding.tolist()],
#                 metadatas=[metadata]
#             )
#             logger.info(f"Stored embedding for post {post_id} in Chroma")
#         except Exception as e:
#             logger.error(f"Error storing post embedding in Chroma: {e}")
#             raise
    
#     def search_similar_need_posts(self, query_embedding: np.ndarray, exclude_owner_id: str, top_k: int = 20):
#         """Find similar NEED posts for OFFER matching"""
#         try:
#             # Get more results to account for filtering
#             results = self.collection.query(
#                 query_embeddings=[query_embedding.tolist()],
#                 n_results=top_k * 2,  # Get extra for filtering
#                 where={"kind": "need"},  # Only search need posts
#                 include=['distances', 'metadatas']
#             )
            
#             # Filter by owner and convert distances
#             filtered_results = {
#                 'ids': [],
#                 'distances': [],
#                 'metadatas': []
#             }
            
#             for i, post_id in enumerate(results['ids'][0]):
#                 metadata = results['metadatas'][0][i]
                
#                 # Skip posts from same owner
#                 if metadata.get('owner_id') == exclude_owner_id:
#                     continue
                
#                 distance = results['distances'][0][i]
#                 similarity = 1.0 - distance
                
#                 filtered_results['ids'].append(post_id)
#                 filtered_results['distances'].append(similarity)
#                 filtered_results['metadatas'].append(metadata)
                
#                 if len(filtered_results['ids']) >= top_k:
#                     break
            
#             return filtered_results
            
#         except Exception as e:
#             logger.error(f"Error searching need posts in Chroma: {e}")
#             raise
    
#     def delete_post(self, post_id: str):
#         """Remove post from vector database"""
#         try:
#             self.collection.delete(ids=[post_id])
#             logger.info(f"Deleted post {post_id} from Chroma")
#         except Exception as e:
#             logger.error(f"Error deleting post from Chroma: {e}")

#     def get_collection_stats(self):
#         """Get statistics about the collection"""
#         try:
#             return {
#                 'count': self.collection.count(),
#                 'collection_name': self.collection.name
#             }
#         except Exception as e:
#             logger.error(f"Error getting Chroma stats: {e}")
#             return {'count': 0, 'error': str(e)}

# # Initialize managers
# user_profile_manager = ChromaUserProfileManager()
# match_post_manager = ChromaMatchPostManager()

# # Updated service functions to use Chroma
# def store_user_embedding_in_chroma(user_id: str, embedding: np.ndarray, source_text: str, user_details: dict):
#     """Store user embedding in Chroma with metadata"""
#     metadata = {
#         'user_id': user_id,
#         'source_text': source_text,
#         'full_name': user_details.get('full_name', ''),
#         'job_title': user_details.get('job_title', ''),
#         'updated_at': str(timezone.now())
#     }
    
#     user_profile_manager.upsert_user_embedding(user_id, embedding, metadata)

# def store_post_embedding_in_chroma(post_id: str, embedding: np.ndarray, post_data: dict):
#     """Store post embedding in Chroma with metadata"""
#     metadata = {
#         'post_id': post_id,
#         'owner_id': post_data['owner_id'],
#         'kind': post_data['kind'],
#         'body_preview': post_data['body'][:100],  # First 100 chars for preview
#         'created_at': str(post_data['created_at'])
#     }
    
#     match_post_manager.store_post_embedding(post_id, embedding, metadata)

# def search_users_chroma(query_embedding: np.ndarray, exclude_user_id: str, top_k: int = 20, threshold: float = 0.4):
#     """Search for similar users using Chroma with AI matching privacy filtering"""
#     # Get more results initially to account for filtering
#     search_multiplier = 3  # Get 3x more results to account for filtering
#     initial_top_k = min(top_k * search_multiplier, 100)  # Cap at 100 to avoid excessive queries
    
#     results = user_profile_manager.search_similar_users(
#         query_embedding, 
#         top_k=initial_top_k,
#         exclude_user_id=exclude_user_id
#     )
    
#     # Apply threshold and privacy filtering
#     filtered_results = []
#     for i, similarity in enumerate(results['distances']):
#         if similarity >= threshold:
#             candidate_user_id = results['ids'][i]
            
#             # Check AI matching eligibility
#             if check_ai_matching_eligibility(candidate_user_id, exclude_user_id):
#                 filtered_results.append({
#                     'user_id': candidate_user_id,
#                     'similarity': similarity,
#                     'metadata': results['metadatas'][i]
#                 })
                
#                 # Stop when we have enough results
#                 if len(filtered_results) >= top_k:
#                     break
    
#     return filtered_results

# def search_need_posts_chroma(query_embedding: np.ndarray, exclude_owner_id: str, top_k: int = 20, threshold: float = 0.25):
#     """Search for similar need posts using Chroma"""
#     results = match_post_manager.search_similar_need_posts(
#         query_embedding,
#         exclude_owner_id=exclude_owner_id,
#         top_k=top_k
#     )
    
#     # Apply threshold filtering
#     filtered_results = []
#     for i, similarity in enumerate(results['distances']):
#         if similarity >= threshold:
#             filtered_results.append({
#                 'post_id': results['ids'][i],
#                 'similarity': similarity,
#                 'metadata': results['metadatas'][i]
#             })
    
#     return filtered_results

# # Migration utilities
# def migrate_faiss_to_chroma():
#     """Migrate existing FAISS data to Chroma"""
#     from .models import ProfileEmbedding, MatchPost
#     from django.utils import timezone
    
#     logger.info("Starting migration from FAISS to Chroma...")
    
#     # Migrate user embeddings
#     user_count = 0
#     for pe in ProfileEmbedding.objects.all():
#         try:
#             user_details = {
#                 'full_name': pe.user.full_name,
#                 'job_title': getattr(pe.user.profile, 'job_title', '') if hasattr(pe.user, 'profile') else ''
#             }
            
#             embedding = np.array(pe.vector, dtype=np.float32)
#             store_user_embedding_in_chroma(
#                 str(pe.user_id),
#                 embedding,
#                 pe.source_text,
#                 user_details
#             )
#             user_count += 1
#         except Exception as e:
#             logger.error(f"Error migrating user {pe.user_id}: {e}")
    
#     # Migrate post embeddings
#     post_count = 0
#     for post in MatchPost.objects.filter(embedding__isnull=False):
#         try:
#             post_data = {
#                 'owner_id': str(post.owner_id),
#                 'kind': post.kind,
#                 'body': post.body,
#                 'created_at': post.created_at
#             }
            
#             embedding = np.array(post.embedding, dtype=np.float32)
#             store_post_embedding_in_chroma(
#                 str(post.id),
#                 embedding,
#                 post_data
#             )
#             post_count += 1
#         except Exception as e:
#             logger.error(f"Error migrating post {post.id}: {e}")
    
#     logger.info(f"Migration completed: {user_count} users, {post_count} posts")
#     return {'users': user_count, 'posts': post_count}

# # Health check function
# def chroma_health_check():
#     """Check Chroma database health"""
#     try:
#         client = get_chroma_client()
#         user_stats = user_profile_manager.get_collection_stats()
#         post_stats = match_post_manager.get_collection_stats()
        
#         return {
#             'status': 'healthy',
#             'user_profiles': user_stats['count'],
#             'match_posts': post_stats['count'],
#             'client_connected': True
#         }
#     except Exception as e:
#         return {
#             'status': 'error',
#             'error': str(e),
#             'client_connected': False
#         }