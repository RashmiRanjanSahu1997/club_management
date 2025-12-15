from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import DashboardTranslation,Translatefields, UserDetails, UserProfile, Role, Permission, RolePermission, UserRole, Translation, TranslationFile
from django.contrib.admin.sites import NotRegistered


class CustomUserDetailAdmin(UserAdmin):
    model = UserDetails
    list_display = ("email", "full_name", "user_type", "is_staff", "is_active", "language","new_notification", "fcm_token", "fcm_type")
    list_filter = ("user_type", "is_staff", "is_active", "language")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal Info", {"fields": ("full_name","language", "fcm_token", "fcm_type","new_notification")}),
        ("Permissions", {"fields": ("user_type", "is_staff", "is_active", "is_superuser","is_profile_complete")}),
        ("Important Dates", {"fields": ("last_login", "created_at", "updated_at")}),  
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("full_name", "email", "password1", "password2", "language", "fcm_token", "fcm_type","new_notification")}
        ),
    )
    search_fields = ("email", "full_name")
    ordering = ("email",)
    readonly_fields = ("last_login","created_at", "updated_at")  

class CustomUserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "profile_visibility", "ai_matching_enabled")
    search_fields = ("user__email", "user__full_name")
    list_filter = ("profile_visibility", "ai_matching_enabled")


@admin.register(Translation)
class TranslationAdmin(admin.ModelAdmin):
    list_display = ("key", "lang", "value")
    search_fields = ("key", "lang", "value")
    list_filter = ("lang",)

@admin.register(TranslationFile)
class TranslationFileAdmin(admin.ModelAdmin):
    list_display = ("id", "file", "uploaded_at", "uploaded_by")
    readonly_fields = ("uploaded_at",)
    search_fields = ("file", "uploaded_by__email")
    list_filter = ("uploaded_at",)
    

# ✅ Register Translatefields model
@admin.register(Translatefields)
class TranslatefieldsAdmin(admin.ModelAdmin):
    list_display = ("field", "nl_label", "en_label", "de_label", "platform", "field_type")
    search_fields = ("field", "nl_label", "en_label", "de_lebel", "platform", "field_type")
    list_filter = ("platform", "field_type")

admin.site.register(UserDetails, CustomUserDetailAdmin)
admin.site.register(UserProfile, CustomUserProfileAdmin)




# RBAC Models


# admin.site.register(UserDetails)
# admin.site.register(UserProfile)
# admin.site.register(Role)
admin.site.register(Permission)
admin.site.register(RolePermission)
admin.site.register(UserRole)
admin.site.register(DashboardTranslation)


