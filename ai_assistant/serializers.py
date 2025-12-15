from rest_framework import serializers
from .models import ProfileSummary
 
# serializers.py
# serializers.py
class ProfileSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileSummary
        fields = [
            "id", "name", "job_title", "skills", "url", "company",
            "address", "logo_url", "social_media_links",
            "facebook_url", "instagram_url", 
            "linkedin_url", 
            "twitter_url", "tiktok_url",
            "status", "error_message", "created_at", "updated_at", "email"
        ]
        read_only_fields = [
            "id", "status", "error_message", "created_at", "updated_at"
        ]


# ai assistant/serializers.py
from users.models import UserDetails


class UserDetailsSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="profile.job_title", read_only=True)
    profile_picture = serializers.SerializerMethodField()
    class Meta:
        model = UserDetails
        fields = ["id", "full_name", "email", "user_type","job_title", "profile_picture"]

    def get_profile_picture(self, obj):
        request = self.context.get("request")
        try:
            # Use hasattr to safely check if profile exists
            if hasattr(obj, 'profile') and obj.profile and obj.profile.profile_picture:
                if request:
                    # Always force HTTPS
                    url = request.build_absolute_uri(obj.profile.profile_picture.url)
                    return url.replace("http://", "https://")
                return obj.profile.profile_picture.url
        except Exception:
            # Handle any profile-related exceptions gracefully
            pass
        return None
class CompanyWithUsersSerializer(serializers.ModelSerializer):
    users = serializers.SerializerMethodField()
    total_user = serializers.SerializerMethodField()

    class Meta:
        model = ProfileSummary
        fields = [
            "id", "company", "address", "logo_url","url",
            "facebook_url", "instagram_url",
            "linkedin_url",
            "twitter_url", "tiktok_url",
            "users", "total_user","logo_file", "email"
        ]
    def validate_address(self, value):
        print(value,'ffsss')
        if isinstance(value, str):
           
            # wrap string into JSON dict
            return {"value": value}
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        # Address: return first value if dict
        if isinstance(instance.address, dict) and instance.address:
            first_value = next(iter(instance.address.values()))
            data["address"] = first_value

        # Logo: return logo_file if uploaded, else logo_url
        if instance.logo_file:
            if request:
                data["logo_url"] = request.build_absolute_uri(instance.logo_file.url)
            else:
                data["logo_url"] = instance.logo_file.url
        else:
            data["logo_url"] = instance.logo_url

        # Remove logo_file from response if you don't want to expose it separately
        data.pop("logo_file", None)

        return data
    
    def get_users(self, obj):
        try:
            # Use prefetch_related to optimize database queries
            users = obj.user.all()
            return UserDetailsSerializer(users, many=True, context=self.context).data
        except Exception as e:
            # Log the error if needed
            print(f"Error serializing users: {e}")
            return []


    def get_total_user(self, obj):
        return obj.user.count()



