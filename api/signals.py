from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import (
    AboutSection, BlogPost, Certificate, Experience, HeroSection,
    MediaFile, Project, SeoSettings, Service, SiteSettings, Skill,
    SocialLink, Testimonial,
)

PORTFOLIO_CACHE_KEY = 'portfolio_bootstrap_v1'

PORTFOLIO_MODELS = [
    HeroSection, AboutSection, Skill, Project, Experience,
    Certificate, Testimonial, BlogPost, SocialLink, SeoSettings,
    SiteSettings, Service,
]

FILE_FIELD_MAP = {
    HeroSection: ['profile_image', 'resume_file', 'video_file'],
    AboutSection: ['profile_image'],
    Project: ['image'],
    Certificate: ['image'],
    Testimonial: ['avatar'],
    BlogPost: ['cover_image'],
    SeoSettings: ['og_image'],
}


def invalidate_portfolio_cache(**kwargs):
    cache.delete(PORTFOLIO_CACHE_KEY)


for _model in PORTFOLIO_MODELS:
    post_save.connect(invalidate_portfolio_cache, sender=_model, weak=False)
    post_delete.connect(invalidate_portfolio_cache, sender=_model, weak=False)


@receiver(post_delete)
def cleanup_media_files_on_delete(sender, instance, **kwargs):
    field_names = FILE_FIELD_MAP.get(sender)
    if not field_names:
        return
    names = []
    for fname in field_names:
        field_val = getattr(instance, fname, None)
        if field_val and getattr(field_val, 'name', None):
            names.append(field_val.name)
    if names:
        MediaFile.objects.filter(name__in=names).delete()
