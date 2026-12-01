import os
from rest_framework import serializers
from .models import (
    HeroSection, AboutSection, Skill, Project, Experience,
    Certificate, Testimonial, BlogPost, ContactMessage,
    SocialLink, SeoSettings, SiteSettings, Service
)

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.svg'}
PDF_EXTS = {'.pdf'}
VIDEO_EXTS = {'.mp4', '.webm'}


def validate_uploaded_file(file_obj, allowed_exts, max_mb, label='File'):
    if not file_obj:
        return file_obj
    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in allowed_exts:
        raise serializers.ValidationError(
            f'{label} must be one of: {", ".join(sorted(allowed_exts))}.'
        )
    max_bytes = max_mb * 1024 * 1024
    if file_obj.size > max_bytes:
        raise serializers.ValidationError(
            f'{label} size must not exceed {max_mb} MB.'
        )
    return file_obj


class HeroSectionSerializer(serializers.ModelSerializer):
    profile_image_url = serializers.SerializerMethodField()
    resume_file_url = serializers.SerializerMethodField()
    video_file_url = serializers.SerializerMethodField()

    class Meta:
        model = HeroSection
        fields = '__all__'

    def validate_profile_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Profile image')

    def validate_resume_file(self, value):
        return validate_uploaded_file(value, PDF_EXTS, 10, 'Resume PDF')

    def validate_video_file(self, value):
        return validate_uploaded_file(value, VIDEO_EXTS, 50, 'Hero video')

    def get_profile_image_url(self, obj):
        if obj.profile_image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.profile_image.url)
            return obj.profile_image.url
        return None

    def get_resume_file_url(self, obj):
        if obj.resume_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.resume_file.url)
            return obj.resume_file.url
        return None

    def get_video_file_url(self, obj):
        if obj.video_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.video_file.url)
            return obj.video_file.url
        return None


class AboutSectionSerializer(serializers.ModelSerializer):
    profile_image_url = serializers.SerializerMethodField()

    class Meta:
        model = AboutSection
        fields = '__all__'

    def validate_profile_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Profile image')

    def get_profile_image_url(self, obj):
        if obj.profile_image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.profile_image.url)
            return obj.profile_image.url
        return None


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = '__all__'


class ProjectSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = '__all__'

    def validate_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Project image')

    def get_image_url(self, obj):
        if obj.image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.image.url)
            return obj.image.url
        return None


class ExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Experience
        fields = '__all__'


class CertificateSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Certificate
        fields = '__all__'

    def validate_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Certificate image')

    def get_image_url(self, obj):
        if obj.image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.image.url)
            return obj.image.url
        return None


class TestimonialSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Testimonial
        fields = '__all__'

    def validate_avatar(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Avatar image')

    def get_avatar_url(self, obj):
        if obj.avatar:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.avatar.url)
            return obj.avatar.url
        return None


class BlogPostSerializer(serializers.ModelSerializer):
    cover_image_url = serializers.SerializerMethodField()

    class Meta:
        model = BlogPost
        fields = '__all__'

    def validate_cover_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'Cover image')

    def get_cover_image_url(self, obj):
        if obj.cover_image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.cover_image.url)
            return obj.cover_image.url
        return None


class ContactMessageSerializer(serializers.ModelSerializer):
    website = serializers.CharField(required=False, allow_blank=True, write_only=True)

    class Meta:
        model = ContactMessage
        fields = '__all__'
        read_only_fields = ['is_read', 'created_at']

    def create(self, validated_data):
        validated_data.pop('website', None)
        return super().create(validated_data)


class SocialLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialLink
        fields = '__all__'


class SeoSettingsSerializer(serializers.ModelSerializer):
    og_image_url = serializers.SerializerMethodField()

    class Meta:
        model = SeoSettings
        fields = '__all__'

    def validate_og_image(self, value):
        return validate_uploaded_file(value, IMAGE_EXTS, 5, 'OG image')

    def get_og_image_url(self, obj):
        if obj.og_image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.og_image.url)
            return obj.og_image.url
        return None


class SiteSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        fields = '__all__'


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = '__all__'


class DashboardStatsSerializer(serializers.Serializer):
    total_projects = serializers.IntegerField()
    total_skills = serializers.IntegerField()
    total_messages = serializers.IntegerField()
    unread_messages = serializers.IntegerField()
    total_blogs = serializers.IntegerField()
    published_blogs = serializers.IntegerField()
    total_testimonials = serializers.IntegerField()
    total_certificates = serializers.IntegerField()
