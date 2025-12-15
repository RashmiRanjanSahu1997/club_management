from rest_framework import status, generics
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from celery import current_app
import re
from users.models import UserProfile
from users.permissions import IsSuperAdmin, IsClubAdmin
from users.utils.i18n import resolve_language
from users.utils.response import localized_response
from .models import ProfileSummary
from .serializers import ProfileSummarySerializer, UserDetailsSerializer
from .tasks import extract_company_data, fetch_linkedin_company_data, fetch_webpage_content, process_profile_bio, fetch_webpage_content_fallback  # process_profile_bio must be a Celery task
from ai_assistant.services.summarizer import generate_bio_with_openai, generate_summary_with_openai  # should accept name, job_title, skills/company_text
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from .models import ProfileSummary
from .serializers import CompanyWithUsersSerializer
from users.pagination import CustomPagination
from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from django.db.models import Count

def _get_current_celery_load():
    """
    Returns number of active + reserved tasks across workers.
    If broker/inspect not reachable, treat as 0 (prefer real-time).
    """
    try:
        i = current_app.control.inspect()
        active = (i.active() or {})
        reserved = (i.reserved() or {})
        a = sum(len(v) for v in active.values()) if active else 0
        r = sum(len(v) for v in reserved.values()) if reserved else 0
        return a + r
    except Exception:
        return 0
 
class StartURLProfileView(generics.CreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSummarySerializer

    def post(self, request):
        # Resolve language for this request (body -> query -> user -> default)
        lang = resolve_language(request)

        url = (request.data.get("url") or "").strip()
        company = (request.data.get("company") or "").strip()
        short_bio = (request.data.get("short_bio") or "").strip()
        job_title = (request.data.get("job_title") or "").strip()
        contact_number = (request.data.get("contact_number") or "").strip()
        addr = (request.data.get("address") or "").strip()
        full_name = (request.data.get("full_name") or "").strip()

        # Require either url OR (short_bio AND job_title)
        if not url and not (short_bio and job_title):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "EITHER_URL_OR_SHORTBIO_REQUIRED",  # add key to translations
                data={},
                lang=lang,
                status_message=False
            )

        # normalized_url = None
        # if url:
        #     normalized_url = re.sub(r"^(https?:\/\/)?(www\.)?", "", url.strip().lower()).rstrip("/")
        #     normalized_url = 'https://' + normalized_url
        

        # Validate company name if provided
        if company and not re.match(r'^[a-zA-Z\s&\.\-]+$', company):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_COMPANY_NAME",
                data={},
                lang=lang,
                status_message=False
            )

        existing_profile = ProfileSummary.objects.filter(url=url).first() if url else None
        is_new = False
        if existing_profile:
            profile = existing_profile
        else:
            profile = ProfileSummary(url=url, company=company or None, status="processing")
            is_new = True

        threshold = getattr(settings, "BIO_SYNC_THRESHOLD", 3)
        load = _get_current_celery_load()

        try:
            if load < threshold:
                company_text = ""
                if url:
                    company_text = fetch_webpage_content(url)
                    if not company_text or len(company_text.strip()) < 200:
                        company_text = fetch_webpage_content_fallback(url)
                    if company_text:
                        profile.raw_text = company_text[:50000]

                # If scraping failed but short_bio + job_title provided, use them
                # Pass lang into generate_summary_with_openai
                if not company_text and (short_bio and job_title):
                    bio = generate_summary_with_openai(
                        company_text="", short_bio=short_bio, job_title=job_title, company=company, lang=lang,
                        temperature=0.3, top_p=0.95, timeout=60
                    )
                else:
                    if company_text:
                        bio = generate_summary_with_openai(
                            company_text=company_text, short_bio=short_bio, job_title=job_title, company=company, lang=lang,
                            temperature=0.3, top_p=0.95, timeout=60
                        )
                    else:
                        return localized_response(
                            status.HTTP_400_BAD_REQUEST,
                            "INSUFFICIENT_DATA_TO_GENERATE",
                            data={},
                            lang=lang,
                            status_message=False
                        )

                # Save user profile
                user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
                user_profile.job_description = bio
                user_profile.short_bio = short_bio
                if contact_number:
                    user_profile.contact_number = contact_number
                if addr:
                    user_profile.address = addr
                if job_title:
                    user_profile.job_title = job_title
                if company:
                    user_profile.title = job_title or user_profile.title
                if full_name:
                    request.user.full_name = full_name
                    request.user.save(update_fields=["full_name"])
                    
                user_profile.save()                    

                # persist ProfileSummary
                if is_new:
                    profile.save()
                profile.user.add(request.user)
                profile.status = "completed"
                profile.company = company or profile.company
                if not profile.raw_text:
                    profile.raw_text = (short_bio or "")[:50000]
                profile.save()

                # optionally extract company info if scraped
                if company_text:
                    extractdata = extract_company_data(company_text, url)
                    addresses = extractdata.get("addresses")
                    if addresses:
                        if isinstance(addresses, list) and len(addresses) > 0:
                            profile.address = addresses[0]
                        elif isinstance(addresses, str):
                            profile.address = addresses
                    profile.logo_url = extractdata.get("logo_url") or profile.logo_url
                    profile.facebook_url = extractdata.get("facebook_url") or profile.facebook_url
                    profile.instagram_url = extractdata.get("instagram_url") or profile.instagram_url
                    profile.linkedin_url = extractdata.get("linkedin_url") or profile.linkedin_url
                    profile.twitter_url = extractdata.get("twitter_url") or profile.twitter_url
                    profile.tiktok_url = extractdata.get("tiktok_url") or profile.tiktok_url
                    profile.email = extractdata.get("email") or profile.email
                    profile.save()

                # localized success message key — add to translations (e.g., "SUCCESSFUL")
                data_payload = {
                    "id": str(profile.id),
                    "name": profile.name,
                    "url": profile.url,
                    "company": profile.company,
                    "status": profile.status,
                    "job_description": user_profile.job_description,
                    "error_message": profile.error_message,
                    "created_at": profile.created_at,
                    "updated_at": profile.updated_at,
                    "contact_number": user_profile.contact_number,
                    "address": user_profile.address,
                    "full_name": request.user.full_name,
                    "job_title":user_profile.job_title
                }

                return localized_response(
                    status.HTTP_200_OK,
                    "SUCCESSFUL",  # add key to translations: en: "successful", nl: "succesvol" (or similar)
                    data=data_payload,
                    lang=lang,
                    status_message=True
                )

            # load >= threshold: queue
            if load >= threshold:
                if is_new:
                    profile.status = "processing"
                    profile.save()
                    profile.user.add(request.user)
                return localized_response(
                    status.HTTP_202_ACCEPTED,
                    "QUEUED_FOR_PROCESSING",
                    data={"id": str(profile.id)},
                    lang=lang,
                    status_message=True
                )

        except Exception as e:
            if is_new:
                try:
                    profile.delete()
                except Exception:
                    pass
            # localized error return
            return localized_response(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "UNEXPECTED_ERROR",  # add key
                data={"detail": str(e)},
                lang=lang,
                status_message=False
            )

            
class StartManualProfileView(generics.CreateAPIView):
    """
    Option 2: User supplies name, job_title, and skills (no scraping).
    Same real-time vs queued fallback as above.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSummarySerializer
 
    def post(self, request):
        name = (request.data.get("name") or "").strip()
        job_title = (request.data.get("job_title") or "").strip()
        skills = request.data.get("skills")  # can be string (CSV/JSON) or list depending on frontend
 
        if not (name and job_title):
            return Response(
                {"error": "name and job_title are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
 
        profile = ProfileSummary.objects.create(
            user=request.user,
            name=name,
            job_title=job_title,
            skills=skills,
            status="processing",
        )
 
        threshold = getattr(settings, "BIO_SYNC_THRESHOLD", 3)
        load = _get_current_celery_load()
 
        if load < threshold:
            # real-time path
            try:
                bio = generate_bio_with_openai(
                    name=name,
                    job_title=job_title,
                    skills=skills,
                    company_text=None,
                    temperature=0.3,
                    top_p=0.95,
                    timeout=60,
                )
 
                profile.bio_summary = bio
                profile.status = "completed"
                profile.save()
 
                return Response(ProfileSummarySerializer(profile).data, status=status.HTTP_200_OK)
 
            except Exception as e:
                profile.status = "failed"
                profile.error_message = str(e)
                profile.save()
                return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
 
        else:
            profile.status = "pending"
            profile.save()
            process_profile_bio.delay(str(profile.id), mode="manual")
            return Response(
                {"message": "High load - queued for background processing", "id": str(profile.id)},
                status=status.HTTP_202_ACCEPTED,
            )
 
 
class ProfileStatusView(generics.RetrieveAPIView):
    """
    Retrieve the ProfileSummary status/result by UUID.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSummarySerializer
    queryset = ProfileSummary.objects.all()
    lookup_field = "id"



class CompanyUserPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "limit"
    page_query_param = "page"
    max_page_size = 100

    def get_paginated_response(self, data):
        total = self.page.paginator.count
        page_num = self.page.number
        total_pages = self.page.paginator.num_pages
        current_limit = self.get_page_size(self.request) or self.page.paginator.per_page
        next_page = page_num + 1 if self.page.has_next() else None
        previous_page = page_num - 1 if self.page.has_previous() else None

        return Response({
            "status": 200,
            "message": "Companies retrieved successfully",
            "status_message": True,
            "data": data,
            "pagination": {
                "total": total,
                "page": page_num,
                "limit": current_limit,
                "totalPages": total_pages,
                "nextPage": next_page,
                "previousPage": previous_page,
            }
        })

class CompanyWithUsersAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, id=None):
        # Optimize queryset with prefetch_related to avoid N+1 queries
        queryset = ProfileSummary.objects.prefetch_related(
            'user__profile'  # Prefetch user profiles to avoid additional queries
        ).annotate(
            total_user=Count('user', distinct=True)
        ).all()

        # --- SEARCH ---
        search_term = request.GET.get("searchTerm") or ""
        search_term = search_term.strip()
        if search_term:
            queryset = queryset.filter(
                Q(company__icontains=search_term) |
                Q(address__icontains=search_term) |
                Q(facebook_url__icontains=search_term) |
                Q(instagram_url__icontains=search_term) 
                # Q(linkedin_url__icontains=search_term)
            )

        # --- SORTING ---
        sort_by = request.GET.get("sortBy") or request.GET.get("sort") or "company"
        order = request.GET.get("order", "asc")

        valid_sort_fields = ["company", "created_at", "updated_at", "name", "total_user"]
        if sort_by not in valid_sort_fields:
            sort_by = "company"

        if order == "desc":
            sort_by = f"-{sort_by}"

        queryset = queryset.order_by(sort_by)

        paginator = CompanyUserPagination()

        if id:
            # Retrieve a single company by ID
            try:
                company = get_object_or_404(queryset, id=id)
                serializer = CompanyWithUsersSerializer(company, context={"request": request})
                return Response({
                    "status": 200,
                    "message": "Company details retrieved successfully",
                    "status_message": True,
                    "data": serializer.data
                }, status=status.HTTP_200_OK)
            except Exception as e:
                return Response({
                    "status": 500,
                    "message": f"Error in retrieving company's details",
                    "status_message": False,
                    "data": None
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # List all companies with pagination
        try:
            paginated_qs = paginator.paginate_queryset(queryset, request)
            serializer = CompanyWithUsersSerializer(
                paginated_qs, 
                many=True, 
                context={"request": request}
            )
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({
                "status": 500,
                "message": f"Error in retrieving company's details",
                "status_message": False,
                "data": []
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class CompanyUpdateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, id):
        company = get_object_or_404(ProfileSummary, id=id)
        # Check if the user is a super admin or club admin
        if request.user.user_type not in ['super_admin', 'club_admin']:
            return Response({
                "status": 403,
                "message": "You do not have permission to update this company",
                "status_message": False
            }, status=status.HTTP_403_FORBIDDEN)
        data = request.data.copy()
        # request = self.context.get("request")  
        # Ensure immutable fields are not updated
        data.pop("company", None)
        data.pop("url", None)
        
        if 'logo_url' in data and isinstance(data['logo_url'], str):
            # Check if it's an existing URL path (not a new file)
            if data['logo_url'].startswith('/media/') or data['logo_url'].startswith('http'):
                data.pop('logo_file',None)

        else:
            if data.get("logo_url"):
                data["logo_file"]= data.get("logo_url")
            data.pop("logo_url", None)

        serializer = CompanyWithUsersSerializer(company, data=data, partial=True,context={"request": request})
        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": 200,
                "message": "Company details updated successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": 400,
            "message": "Validation error",
            "status_message": False,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class CompanyDeleteAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, id):
        company = get_object_or_404(ProfileSummary, id=id)
        # Check if the user is a super admin or club admin
        if request.user.user_type not in ['super_admin', 'club_admin']:
            return Response({
                "status": 403,
                "message": "You do not have permission to delete this company",
                "status_message": False
            }, status=status.HTTP_403_FORBIDDEN)
        company.delete()

        return Response({
            "status": 200,
            "message": "Company deleted successfully",
            "status_message": True
        }, status=status.HTTP_200_OK)


# views.py
class CompanyUsersListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, company_id):
        # ✅ Check if company exists
        company = get_object_or_404(ProfileSummary, id=company_id)
        print(company,'ffggh')

        # ✅ Get all users related to this company
        queryset = company.user.all().select_related("profile")
        print(queryset,'hhhhh')
        # --- SEARCH ---
        search_term = request.GET.get("searchTerm") or ""
        search_term = search_term.strip()
        if search_term:
            queryset = queryset.filter(
                Q(full_name__icontains=search_term) |
                Q(email__icontains=search_term) |
                Q(profile__job_title__icontains=search_term)
            )

        # --- SORTING ---
        sort_by = request.GET.get("sort", "full_name")
        order = request.GET.get("order", "asc")

        valid_sort_fields = ["full_name", "email", "created_at", "updated_at"]
        if sort_by not in valid_sort_fields:
            sort_by = "full_name"

        if order == "desc":
            sort_by = f"-{sort_by}"

        queryset = queryset.order_by(sort_by)

        # --- PAGINATION ---
        paginator = CompanyUserPagination()
        paginated_qs = paginator.paginate_queryset(queryset, request)

        serializer = UserDetailsSerializer(
            paginated_qs, many=True, context={"request": request}
        )
        return paginator.get_paginated_response(serializer.data)
