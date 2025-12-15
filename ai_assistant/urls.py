# urls.py
from django.urls import path, include
from .views import CompanyDeleteAPIView, CompanyUpdateAPIView, CompanyUsersListAPIView, CompanyWithUsersAPIView, StartURLProfileView, StartManualProfileView

urlpatterns = [
    # Option 1: User provides a company URL
    path("generate-bio-from-url/", StartURLProfileView.as_view(), name="generate-bio-from-url"),

    # Option 2: User provides skills manually
    path("generate-bio-from-skills/", StartManualProfileView.as_view(), name="generate-bio-from-skills"),

    
    path("companies-with-users/", CompanyWithUsersAPIView.as_view(), name="companies-with-users"),
    path("companies-with-users/<uuid:id>/", CompanyWithUsersAPIView.as_view(), name="company-with-users-detail"),
    path("companies-with-users/<uuid:id>/update/", CompanyUpdateAPIView.as_view(), name="company-update"),
    path("companies-with-users/<uuid:id>/delete/", CompanyDeleteAPIView.as_view(), name="company-delete"),
    # urls.py
    path("companies/<uuid:company_id>/users/",CompanyUsersListAPIView.as_view(),name="company-users-list"),

]