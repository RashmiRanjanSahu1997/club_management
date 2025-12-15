# ai_assistant/services.py
import os
import requests
from typing import Optional

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
# Model name used by Openai for 4o mini
OPENAI_MODEL = "gpt-4o-mini-2024-07-18"

class OpenaiAPIError(Exception):
    pass

# services/summarizers.py
def _build_bio_prompt(name: str, job_title: str, skills: str = None, company_text: str = None):
    """
    Creates system+user messages to generate a short, professional bio.
    """
    system = (
        "You are a helpful assistant that writes short, professional biographies "
        "for user profiles. The bio should be concise, polished, and factual. "
        "Avoid marketing fluff unless it's clearly in the source text."
    )

    if company_text:
        user = (
            f"Generate a professional bio for {name}, who works as a {job_title}. "
            f"Base it on the following company/organization description:\n\n{company_text}\n\n"
            "Limit the bio to 3–4 sentences."
        )
    else:
        user = (
            f"Generate a professional bio for {name}, who works as a {job_title}. "
            f"Skills: {skills or 'N/A'}. "
            "Limit the bio to 3–4 sentences."
        )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def generate_bio_with_openai(name, job_title, skills=None, company_text=None, max_tokens: int = 300, temperature: float = 0.4, top_p: float = 0.95,
    timeout: int = 60):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise OpenaiAPIError("OPENAI_API_KEY not set in environment")

    messages = _build_bio_prompt(name, job_title, skills, company_text)

    payload = {
        "model": OPENAI_MODEL,
        "messages": messages,
        "temperature": 0.4,
        "top_p": 0.95,
        "max_tokens": 300,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(OPENAI_API_URL, json=payload, headers=headers, timeout=60)
    if resp.status_code != 200:
        raise OpenaiAPIError(f"Openai API error {resp.status_code}: {resp.text}")

    return resp.json()["choices"][0]["message"]["content"].strip()

# def generate_summary_with_openai(company_text: str, linkedin_text: str = "", max_tokens: int = 300, temperature: float = 0.4, top_p: float = 0.95, timeout: int = 60):
#     api_key = os.getenv("OPENAI_API_KEY")
#     if not api_key:
#         raise OpenaiAPIError("OPENAI_API_KEY not set in environment")

#     # Determine what data we have
#     has_company = company_text and len(company_text.strip()) > 100
#     has_linkedin = linkedin_text and len(linkedin_text.strip()) > 100

#     if not has_company and not has_linkedin:
#         raise OpenaiAPIError("Insufficient data to generate summary")

#     system = (
#         "You are an expert HR assistant who creates professional job descriptions. "
#         "Write concise, factual descriptions based on the provided information. "
#         "Focus on the person's role, responsibilities, and expertise."
#     )

#     if has_company and has_linkedin:
#         user = (
#             "Create a professional job description (4-6 sentences) combining these sources:\n\n"
#             "**Company Website:**\n"
#             f"{company_text[:2500]}\n\n"
#             "**LinkedIn Profile:**\n"
#             f"{linkedin_text[:2500]}\n\n"
#             "Describe this person's role at the company, their key responsibilities, skills, "
#             "and contributions. Use specific details from both sources."
#         )
#     elif has_linkedin:
#         user = (
#             "Create a professional job description (4-6 sentences) based on this LinkedIn profile:\n\n"
#             f"{linkedin_text[:3000]}\n\n"
#             "Describe the person's role, responsibilities, key skills, and professional achievements."
#         )
#     elif has_company:  # Only company data
#         user = (
#             "Create a professional job description (4-6 sentences) for a team member at this company:\n\n"
#             f"{company_text[:3000]}\n\n"
#             "Based on the company's business and services, describe a typical role and responsibilities "
#             "for a professional working here. Focus on the company's domain and required expertise."
#         )
#     else:
#         user = (
#             "Mention to User as there have no sufficent data"
#         )

#     payload = {
#         "model": OPENAI_MODEL,
#         "messages": [
#             {"role": "system", "content": system},
#             {"role": "user", "content": user},
#         ],
#         "temperature": temperature,
#         "top_p": top_p,
#         "max_tokens": max_tokens,
#     }

#     headers = {
#         "Authorization": f"Bearer {api_key}",
#         "Content-Type": "application/json",
#     }

#     resp = requests.post(OPENAI_API_URL, json=payload, headers=headers, timeout=timeout)
#     if resp.status_code != 200:
#         raise OpenaiAPIError(f"Openai API error {resp.status_code}: {resp.text}")

#     return resp.json()["choices"][0]["message"]["content"].strip()

def generate_summary_with_openai(company_text: str = "",
                                 short_bio: str = "",
                                 job_title: str = "",
                                 company: str = "",
                                 lang: str = "en",
                                 max_tokens: int = 200,
                                 temperature: float = 0.3,
                                 top_p: float = 0.9,
                                 timeout: int = 60) -> str:
    """
    Generate a personal bio (2-4 sentences). If lang == "nl" generate in Dutch.
    Params:
      - company_text (optional): scraped company text
      - short_bio (required): user short bio
      - job_title (required)
      - company (optional): company name (short)
      - lang: 'en' or 'nl'
    """
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    if not OPENAI_API_KEY:
        raise OpenaiAPIError("OPENAI_API_KEY not set in environment")

    job_title = (job_title or "").strip()
    short_bio = (short_bio or "").strip()
    company_name = (company or "").strip()
    company_text = (company_text or "").strip()
    lang = (lang or "en").lower()

    if not job_title:
        raise ValueError("job_title is required")
    if not short_bio:
        raise ValueError("short_bio is required")

    # Base system prompt — keep instruction not to produce job posting
    system = (
        "You are an expert assistant that writes short, personal professional bios.\n"
        "Produce a natural, first-person bio (2–4 sentences) describing the person's experience, "
        "skills, and the value they deliver.\n"
        "- NEVER create a job posting or hiring description.\n"
        "- Do NOT invent facts that are not in the provided inputs.\n"
        "- Keep it factual, concise, and first-person (I / I'm / I have...).\n"
    )

    # Language instruction
    if lang == "nl":
        language_instruction = "Write the bio in Dutch (Nederlands)."
    else:
        language_instruction = "Write the bio in English."

    # Company context: include company name + short company_text if available
    extra_company_context = ""
    if company_name:
        extra_company_context += f"The person works at {company_name}. "
    if company_text and len(company_text) > 50:
        extra_company_context += f"Company context: {company_text[:800]}"

    user_message = (
        f"{language_instruction}\n\n"
        f"Job title: {job_title}\n\n"
        f"Short bio: {short_bio}\n\n"
        f"{extra_company_context}\n\n"
        "Using ONLY the information above, write a 2–4 sentence first-person professional bio. "
        "Mention the company naturally in one sentence if provided. Do not produce a job posting."
    )

    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_message},
        ],
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
    }

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(OPENAI_API_URL, json=payload, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        raise OpenaiAPIError(f"OpenAI API error {resp.status_code}: {resp.text}")

    try:
        text = resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        raise OpenaiAPIError(f"Malformed OpenAI response: {e} -- {resp.text}")

    # Simple safety: if model accidentally produced a hiring phrase, attempt a minimal fix
    job_posting_starts = ("we are", "looking for", "seeking", "responsibilities", "the ideal candidate")
    if text and text.lower().startswith(job_posting_starts):
        # prepend "I am" if it's obviously a job posting start — quick heuristic
        text = ("Ik ben " if lang == "nl" else "I am ") + text

    return text
