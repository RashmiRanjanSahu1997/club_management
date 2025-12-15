from django.urls import path, include
from .views import TranslateEventToDutchView,TranslateNewsToDutchView, TranslatefieldsBulkUpsertView, TranslatefieldsCreateView, TranslatefieldsDetailView, TranslatefieldsLangListView, TranslatefieldsListView, TranslatefieldsUpdateView, UserRegistrationView, UserLoginView, ClubAdminLoginView,ProfileDetailView,UserForgotPasswordView, AdminEditProfileView, SocialRegistrationView, SuperAdminListView, DemoteSuperAdminView, ManualProfileSetupView, UserListView, ActivateUserView, DeactivateUserView, DeleteUserView, ForgotPasswordOTPView, GetUserByEmailView,UserProfileDetailView
from .views import DashboardTranslationAllWordAPIView,DashboardTranslationAPIView,UserResetPasswordView, EmailVerificationView, GoogleSocialLoginAPIView, FacebookSocialLoginAPIView, AppleSocialLoginAPIView, RbacMeView, RoleListView, AssignRoleView, LogoutView, ProfileMeView, MenuView, SuperAdminLoginView, CreateSuperAdminView, VerifyPasswordOTPView, ResetPasswordWithOTPView, ResendPasswordOTPView, TranslationUploadView, TranslationFetchView, TranslationFileView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

urlpatterns = [
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('register/', UserRegistrationView.as_view(), name='user-register'),
    path('login/', UserLoginView.as_view(), name='login'),
    path('forgot-password/', UserForgotPasswordView.as_view(), name='forgot-password'),
    path('reset-password/', UserResetPasswordView.as_view(), name='reset-password'),
    path('verify-email/', EmailVerificationView.as_view(), name='verify-email'),
    path('social/google/', GoogleSocialLoginAPIView.as_view(), name='google-social-login'),
    path('social/facebook/', FacebookSocialLoginAPIView.as_view(), name='facebook-social-login'),
    path('social/apple/', AppleSocialLoginAPIView.as_view(), name='apple-social-login'),
    path("edit-profile/", AdminEditProfileView.as_view(), name="admin-edit-profile"),
    path('social/register/', SocialRegistrationView.as_view(), name='social-register'),
    path("list-super-admins/", SuperAdminListView.as_view(), name="super-admins-list"),
    path('profile/manual/', ManualProfileSetupView.as_view(), name='profile-manual-setup'),
    path("list-users/", UserListView.as_view(), name="list-users"),
    path("activate/<uuid:user_id>/", ActivateUserView.as_view(), name="activate-user"),
    path("deactivate/<uuid:user_id>/", DeactivateUserView.as_view(), name="deactivate-user"),
    path("delete/<uuid:user_id>/", DeleteUserView.as_view(), name="delete-user"),
    path('forgot-otp/', ForgotPasswordOTPView.as_view(), name='password-forgot-otp'),
    path('verify-otp/', VerifyPasswordOTPView.as_view(), name='password-verify-otp'),
    path('reset-otp/', ResetPasswordWithOTPView.as_view(), name='password-reset-with-otp'),
    path('resend-otp/', ResendPasswordOTPView.as_view(), name='password-resend-otp'),
    path("get-user/", GetUserByEmailView.as_view(), name="get-user"),

    path("demote-super-admin/", DemoteSuperAdminView.as_view(), name="demote-super-admin"),

    # RBAC
    path('me/', RbacMeView.as_view(), name='rbac-me'),
    path('roles/', RoleListView.as_view(), name='rbac-roles'),
    path('assign-role/', AssignRoleView.as_view(), name='rbac-assign'),

    path('super-admin/login/', SuperAdminLoginView.as_view(), name='super-admin-login'),
    path('club-admin/login/', ClubAdminLoginView.as_view(), name='club-admin-login'),

    # Create-super-admin
    path('create-super-admin/', CreateSuperAdminView.as_view(), name='create-super-admin'),


    path('logout/', LogoutView.as_view(),name='logout'),

    path('profile/<uuid:user_id>/', ProfileDetailView.as_view(), name='user-profile'),

    path('menu/',MenuView.as_view(), name='nav-menu'),
    path("user/profile/", UserProfileDetailView.as_view(), name="user-profile-detail"),
    path("translations/upload/", TranslationUploadView.as_view(), name="translation-upload"),
    path("translations/", TranslationFetchView.as_view(), name="translation-fetch"),
    path("translations/file/", TranslationFileView.as_view(), name="translation-file"),
    path('translatefields/', TranslatefieldsCreateView.as_view(), name='translatefields-create'),
    path('translatefields/list/', TranslatefieldsListView.as_view(), name='translatefields-list'),
    path('translatefields/list/<uuid:id>/', TranslatefieldsDetailView.as_view(), name='translatefields-detail'),
    path('translatefields/<uuid:id>/', TranslatefieldsUpdateView.as_view(), name='translatefields-update'),
    #+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
    path('translations_dashboard/', DashboardTranslationAPIView.as_view(), name='translations-dashboard'),
    path('translations_dashboard/create/', DashboardTranslationAPIView.as_view(), name='translations-dashboard-create'),
    path('translations_dashboard/<uuid:id>/', DashboardTranslationAPIView.as_view(), name='translations-dashboard-single'),
    path('translations_dashboard/words/all/', DashboardTranslationAllWordAPIView.as_view(), name='translations-dashboard-all-words'),
    path('translations_dashboard/update/<uuid:id>/', DashboardTranslationAPIView.as_view(), name='translations-dashboard-update'),
    #+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
    path("event/translate/dutch/", TranslateEventToDutchView.as_view(), name="translate_event_to_dutch"),
    path("news/translate/dutch/", TranslateNewsToDutchView.as_view(), name="translate_news_to_dutch"),
    path("translatefields/bulk-upsert/", TranslatefieldsBulkUpsertView.as_view(), name="translatefields-bulk-upsert"),
    path("translatefields/lang-list/", TranslatefieldsLangListView.as_view(), name="translatefields-lang-list"),

]
