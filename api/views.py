"""
Django views for the portfolio API.
"""

import calendar
import hashlib
import logging
import os
import re
import threading
from urllib.parse import unquote, urlparse
from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMessage
from django.db import OperationalError, ProgrammingError, connection
from django.db.models import Count, Sum
from django.db.models.functions import Length, TruncMonth
from django.http import Http404, HttpResponse
from django.utils import timezone

from django_filters.rest_framework import DjangoFilterBackend

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

logger = logging.getLogger(__name__)

from .models import (
    AboutSection, AnalyticsEvent, BlogPost, Certificate, ContactMessage,
    Experience, HeroSection, MediaFile, Project, SeoSettings, Service,
    SiteSettings, SiteVisit, Skill, SocialLink, Testimonial,
)
from .serializers import (
    AboutSectionSerializer, BlogPostSerializer, CertificateSerializer,
    ContactMessageSerializer, ExperienceSerializer, HeroSectionSerializer,
    ProjectSerializer, SeoSettingsSerializer, ServiceSerializer,
    SiteSettingsSerializer, SkillSerializer, SocialLinkSerializer,
    TestimonialSerializer,
)
from .signals import PORTFOLIO_CACHE_KEY


class ContactRateThrottle(AnonRateThrottle):
    scope = 'contact'


class VisitRateThrottle(AnonRateThrottle):
    scope = 'visit'


def _detect_device(request):
    ua = request.META.get('HTTP_USER_AGENT', '')
    return 'mobile' if re.search(r'Mobile|Android|iPhone|iPad', ua, re.IGNORECASE) else 'desktop'


def _send_contact_email(name, email_addr, subject, message_text):
    try:
        email_body = (
            f'New contact form message\n\n'
            f'Name:    {name}\n'
            f'Email:   {email_addr}\n'
            f'Subject: {subject}\n\n'
            f'Message:\n{message_text}\n\n'
            f'Reply directly to this email to respond to {name}.'
        )
        email = EmailMessage(
            subject=f'Portfolio Contact: {subject} - from {name}',
            body=email_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.RECIPIENT_EMAIL],
            reply_to=[email_addr],
        )
        email.send(fail_silently=False)
    except Exception as e:
        logger.error(f"Error sending contact email notification: {e}", exc_info=True)


# ---------------------------------------------------------------------------
# Custom permission
# ---------------------------------------------------------------------------

class IsAdminOrReadOnly(permissions.BasePermission):
    """Allow safe (read-only) methods to everyone; write access only to staff."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user and request.user.is_staff


# ---------------------------------------------------------------------------
# Auth helpers (Logout with Blacklist + Admin Password Change)
# ---------------------------------------------------------------------------

class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response({'status': 'logged_out'})
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'status': 'logged_out'})
        except TokenError:
            return Response({'error': 'Invalid or expired token'}, status=status.HTTP_400_BAD_REQUEST)


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def post(self, request):
        current_password = request.data.get('current_password', '')
        new_password = request.data.get('new_password', '')
        if not request.user.check_password(current_password):
            return Response({'error': 'Current password is incorrect.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(new_password, user=request.user)
        except DjangoValidationError as exc:
            return Response({'error': ' '.join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(new_password)
        request.user.save()
        return Response({'status': 'password_updated'})


# ---------------------------------------------------------------------------
# Singleton section views (Hero, About, Seo, SiteSettings)
# ---------------------------------------------------------------------------

class HeroSectionView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def get(self, request):
        try:
            hero = HeroSection.objects.filter(is_active=True).first()
            if not hero:
                return Response(status=status.HTTP_204_NO_CONTENT)
            serializer = HeroSectionSerializer(hero, context={'request': request})
            return Response(serializer.data)
        except (OperationalError, ProgrammingError):
            return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request):
        try:
            hero = HeroSection.objects.first()
            if not hero:
                hero = HeroSection.objects.create()
            serializer = HeroSectionSerializer(
                hero, data=request.data, partial=True, context={'request': request}
            )
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except (OperationalError, ProgrammingError) as e:
            return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class AboutSectionView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def get(self, request):
        try:
            about = AboutSection.objects.filter(is_active=True).first()
            if not about:
                return Response(status=status.HTTP_204_NO_CONTENT)
            serializer = AboutSectionSerializer(about, context={'request': request})
            return Response(serializer.data)
        except (OperationalError, ProgrammingError):
            return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request):
        try:
            about = AboutSection.objects.first()
            if not about:
                about = AboutSection.objects.create()
            serializer = AboutSectionSerializer(
                about, data=request.data, partial=True, context={'request': request}
            )
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except (OperationalError, ProgrammingError) as e:
            return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class SeoSettingsView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def get(self, request):
        try:
            seo = SeoSettings.objects.first()
            if not seo:
                return Response(status=status.HTTP_204_NO_CONTENT)
            serializer = SeoSettingsSerializer(seo, context={'request': request})
            return Response(serializer.data)
        except (OperationalError, ProgrammingError):
            return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request):
        try:
            seo = SeoSettings.objects.first()
            if not seo:
                seo = SeoSettings.objects.create()
            serializer = SeoSettingsSerializer(
                seo, data=request.data, partial=True, context={'request': request}
            )
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except (OperationalError, ProgrammingError) as e:
            return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class SiteSettingsView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def get(self, request):
        try:
            s = SiteSettings.objects.first()
            if not s:
                return Response(status=status.HTTP_204_NO_CONTENT)
            serializer = SiteSettingsSerializer(s)
            return Response(serializer.data)
        except (OperationalError, ProgrammingError):
            return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request):
        try:
            s = SiteSettings.objects.first()
            if not s:
                s = SiteSettings.objects.create()
            serializer = SiteSettingsSerializer(s, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except (OperationalError, ProgrammingError) as e:
            return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


# ---------------------------------------------------------------------------
# ViewSets (list/detail endpoints via DefaultRouter)
# ---------------------------------------------------------------------------

class SkillViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = SkillSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['category', 'is_active']

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Skill.objects.all()
            return Skill.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Skill.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class ProjectViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = ProjectSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['category', 'is_featured', 'is_active']

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Project.objects.all()
            return Project.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Project.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class ExperienceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = ExperienceSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['type', 'is_active']

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Experience.objects.all()
            return Experience.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Experience.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class CertificateViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = CertificateSerializer

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Certificate.objects.all()
            return Certificate.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Certificate.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class TestimonialViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = TestimonialSerializer

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Testimonial.objects.all()
            return Testimonial.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Testimonial.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class BlogPostViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = BlogPostSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['is_published', 'category']

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return BlogPost.objects.all()
            return BlogPost.objects.filter(is_published=True)
        except (OperationalError, ProgrammingError):
            return BlogPost.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class ContactMessageViewSet(viewsets.ModelViewSet):
    serializer_class = ContactMessageSerializer

    def get_throttles(self):
        if self.action == 'create':
            return [ContactRateThrottle()]
        return []

    def get_permissions(self):
        if self.action == 'create':
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def get_queryset(self):
        try:
            return ContactMessage.objects.all()
        except (OperationalError, ProgrammingError):
            return ContactMessage.objects.none()

    def create(self, request, *args, **kwargs):
        try:
            # Honeypot spam trap: bots filling hidden "website" field get silent 201 without DB/email
            if request.data.get('website'):
                return Response({'status': 'received'}, status=status.HTTP_201_CREATED)

            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            msg = serializer.save()

            if settings.EMAIL_BACKEND == 'django.core.mail.backends.locmem.EmailBackend':
                _send_contact_email(msg.name, msg.email, msg.subject, msg.message)
            else:
                threading.Thread(
                    target=_send_contact_email,
                    args=(msg.name, msg.email, msg.subject, msg.message),
                    daemon=True,
                ).start()

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except (OperationalError, ProgrammingError):
            return Response(
                {'error': 'Database not ready. Please try again later.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class SocialLinkViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = SocialLinkSerializer

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return SocialLink.objects.all()
            return SocialLink.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return SocialLink.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


class ServiceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = ServiceSerializer

    def get_queryset(self):
        try:
            if self.request.user.is_authenticated and self.request.user.is_staff:
                return Service.objects.all()
            return Service.objects.filter(is_active=True)
        except (OperationalError, ProgrammingError):
            return Service.objects.none()

    def list(self, request, *args, **kwargs):
        try:
            return super().list(request, *args, **kwargs)
        except (OperationalError, ProgrammingError):
            return Response([])


# ---------------------------------------------------------------------------
# Bootstrap Endpoint (Cached)
# ---------------------------------------------------------------------------

class PortfolioBootstrapView(APIView):
    """Single-request bootstrap payload for initial portfolio page load."""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        cached = cache.get(PORTFOLIO_CACHE_KEY)
        if cached is not None:
            return Response(cached)

        ctx = {'request': request}
        try:
            settings_obj = SiteSettings.objects.first()
            hero_obj = HeroSection.objects.filter(is_active=True).first()
            about_obj = AboutSection.objects.filter(is_active=True).first()
            seo_obj = SeoSettings.objects.first()
            payload = {
                'settings': SiteSettingsSerializer(settings_obj).data if settings_obj else None,
                'hero': HeroSectionSerializer(hero_obj, context=ctx).data if hero_obj else None,
                'about': AboutSectionSerializer(about_obj, context=ctx).data if about_obj else None,
                'seo': SeoSettingsSerializer(seo_obj, context=ctx).data if seo_obj else None,
                'skills': SkillSerializer(Skill.objects.filter(is_active=True), many=True).data,
                'services': ServiceSerializer(Service.objects.filter(is_active=True), many=True).data,
                'projects': ProjectSerializer(Project.objects.filter(is_active=True), many=True, context=ctx).data,
                'experience': ExperienceSerializer(Experience.objects.filter(is_active=True), many=True).data,
                'certificates': CertificateSerializer(Certificate.objects.filter(is_active=True), many=True, context=ctx).data,
                'testimonials': TestimonialSerializer(Testimonial.objects.filter(is_active=True), many=True, context=ctx).data,
                'blogs': BlogPostSerializer(BlogPost.objects.filter(is_published=True)[:3], many=True, context=ctx).data,
                'social_links': SocialLinkSerializer(SocialLink.objects.filter(is_active=True), many=True).data,
            }
            cache.set(PORTFOLIO_CACHE_KEY, payload, timeout=60)
            return Response(payload)
        except (OperationalError, ProgrammingError) as e:
            return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


# ---------------------------------------------------------------------------
# Admin-only views & Analytics
# ---------------------------------------------------------------------------

class DashboardStatsView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        try:
            now = timezone.now()
            visits = (
                SiteVisit.objects.annotate(month_ts=TruncMonth('timestamp'))
                .values('month_ts')
                .annotate(views=Count('id'))
                .order_by('month_ts')
            )

            visit_dict = {
                (v['month_ts'].year, v['month_ts'].month): v['views']
                for v in visits
                if v['month_ts']
            }

            chart_data = []
            for i in range(5, -1, -1):
                total_months = now.year * 12 + (now.month - 1) - i
                yr = total_months // 12
                m = total_months % 12 + 1
                month_abbr = calendar.month_abbr[m]
                chart_data.append({
                    'month': f'{month_abbr} {str(yr)[2:]}',
                    'views': visit_dict.get((yr, m), 0),
                })

            top_projects = list(
                AnalyticsEvent.objects.filter(
                    event_type__in=['project_open', 'project_live_click', 'project_play_click', 'project_github_click']
                )
                .exclude(label='')
                .values('label')
                .annotate(clicks=Count('id'))
                .order_by('-clicks')[:5]
            )

            device_counts = {
                row['device_type'] or 'desktop': row['total']
                for row in SiteVisit.objects.values('device_type').annotate(total=Count('id'))
            }

            media_agg = MediaFile.objects.aggregate(total_bytes=Sum(Length('content')))
            media_bytes = media_agg.get('total_bytes') or 0

            data = {
                'total_projects': Project.objects.count(),
                'total_skills': Skill.objects.count(),
                'total_messages': ContactMessage.objects.count(),
                'unread_messages': ContactMessage.objects.filter(is_read=False).count(),
                'total_blogs': BlogPost.objects.count(),
                'published_blogs': BlogPost.objects.filter(is_published=True).count(),
                'total_testimonials': Testimonial.objects.count(),
                'total_certificates': Certificate.objects.count(),
                'total_visits': SiteVisit.objects.count(),
                'resume_downloads': AnalyticsEvent.objects.filter(event_type='resume_download').count(),
                'project_clicks': AnalyticsEvent.objects.filter(
                    event_type__in=['project_open', 'project_live_click', 'project_play_click', 'project_github_click']
                ).count(),
                'media_files_count': MediaFile.objects.count(),
                'media_storage_mb': round(media_bytes / (1024 * 1024), 2),
                'top_projects': top_projects,
                'device_breakdown': {
                    'desktop': device_counts.get('desktop', 0),
                    'mobile': device_counts.get('mobile', 0),
                },
                'chartData': chart_data,
            }
            return Response(data)
        except (OperationalError, ProgrammingError):
            return Response({
                'total_projects': 0,
                'total_skills': 0,
                'total_messages': 0,
                'unread_messages': 0,
                'total_blogs': 0,
                'published_blogs': 0,
                'total_testimonials': 0,
                'total_certificates': 0,
                'total_visits': 0,
                'resume_downloads': 0,
                'project_clicks': 0,
                'top_projects': [],
                'device_breakdown': {'desktop': 0, 'mobile': 0},
                'chartData': [],
            })


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@throttle_classes([VisitRateThrottle])
def track_visit(request):
    try:
        path = str(request.data.get('path', '/'))[:255]
        raw_ref = str(request.data.get('referrer', ''))
        ref_host = urlparse(raw_ref).netloc[:255] if raw_ref else ''
        SiteVisit.objects.create(
            path=path,
            device_type=_detect_device(request),
            referrer=ref_host,
        )
        return Response({'status': 'recorded'})
    except (OperationalError, ProgrammingError):
        return Response({'status': 'ignored'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@throttle_classes([VisitRateThrottle])
def track_event(request):
    event_type = str(request.data.get('event_type', '')).strip()[:64]
    if not event_type:
        return Response({'error': 'event_type required'}, status=status.HTTP_400_BAD_REQUEST)
    label = str(request.data.get('label', '')).strip()[:255]
    raw_target = request.data.get('target_id')
    try:
        target_id = int(raw_target) if raw_target is not None else None
    except (TypeError, ValueError):
        target_id = None
    try:
        AnalyticsEvent.objects.create(
            event_type=event_type,
            label=label,
            target_id=target_id,
            device_type=_detect_device(request),
        )
        return Response({'status': 'recorded'})
    except (OperationalError, ProgrammingError):
        return Response({'status': 'ignored'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(['PATCH'])
@permission_classes([permissions.IsAdminUser])
def mark_message_read(request, pk):
    try:
        msg = ContactMessage.objects.get(pk=pk)
        msg.is_read = True
        msg.save()
        return Response({'status': 'marked as read'})
    except ContactMessage.DoesNotExist:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    except (OperationalError, ProgrammingError) as e:
        return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


# ---------------------------------------------------------------------------
# Health check, Sitemap, Robots & Media Streaming
# ---------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def health_check(request):
    """Public health check; detailed diagnostics are restricted to authenticated staff."""
    is_admin = bool(request.user and request.user.is_authenticated and request.user.is_staff)
    result = {'status': 'ok', 'database': 'unknown'}

    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        result['database'] = 'connected'

        if is_admin:
            tables = connection.introspection.table_names()
            result['tables_found'] = len(tables)
            result['has_hero_table'] = 'api_herosection' in tables
            result['db_engine'] = connection.settings_dict.get('ENGINE', 'unknown')
            result['database_url_set'] = bool(os.getenv('DATABASE_URL'))
            result['migration_needed'] = not result['has_hero_table']

        return Response(result)
    except Exception as e:
        result['status'] = 'error'
        result['database'] = 'failed'
        if is_admin:
            result['error'] = str(e)
        return Response(result, status=status.HTTP_503_SERVICE_UNAVAILABLE)


def sitemap_xml(request):
    base_url = os.getenv('FRONTEND_URL', 'https://fuzailscript.netlify.app').rstrip('/')
    urls = [
        f'{base_url}/',
        f'{base_url}/blog',
    ]
    try:
        for post in BlogPost.objects.filter(is_published=True).only('slug'):
            urls.append(f'{base_url}/blog/{escape(post.slug)}')
        for proj in Project.objects.filter(is_active=True).only('id'):
            urls.append(f'{base_url}/projects/{proj.id}')
    except (OperationalError, ProgrammingError):
        pass

    items = ''.join(f'<url><loc>{u}</loc><changefreq>weekly</changefreq></url>' for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    return HttpResponse(xml, content_type='application/xml')


def robots_txt(request):
    base_url = os.getenv('FRONTEND_URL', 'https://fuzailscript.netlify.app').rstrip('/')
    body = f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {base_url}/api/sitemap.xml\n"
    return HttpResponse(body, content_type='text/plain')


def serve_media(request, name):
    name = unquote(name)
    try:
        f = MediaFile.objects.get(name=name)
    except MediaFile.DoesNotExist:
        raise Http404('Media file not found')

    data = bytes(f.content)
    total_len = len(data)
    etag = f'"{hashlib.md5(data).hexdigest()}"'

    if request.META.get('HTTP_IF_NONE_MATCH') == etag:
        response = HttpResponse(status=304)
        response['ETag'] = etag
        response['Cache-Control'] = 'public, max-age=86400'
        response['Accept-Ranges'] = 'bytes'
        return response

    range_header = request.META.get('HTTP_RANGE', '').strip()
    if range_header.startswith('bytes='):
        match = re.match(r'^bytes=(\d*)-(\d*)$', range_header)
        if match and (match.group(1) or match.group(2)):
            start_str, end_str = match.group(1), match.group(2)
            if start_str == '':
                # Suffix byte range: bytes=-500
                suffix_len = int(end_str)
                start = max(0, total_len - suffix_len)
                end = total_len - 1
            else:
                start = int(start_str)
                end = int(end_str) if end_str else total_len - 1

            if start >= total_len or end < start:
                resp = HttpResponse(status=416)
                resp['Content-Range'] = f'bytes */{total_len}'
                return resp

            end = min(end, total_len - 1)
            chunk = data[start:end + 1]
            resp = HttpResponse(chunk, status=206, content_type=f.content_type)
            resp['Content-Range'] = f'bytes {start}-{end}/{total_len}'
            resp['Content-Length'] = str(len(chunk))
            resp['Accept-Ranges'] = 'bytes'
            resp['ETag'] = etag
            resp['Cache-Control'] = 'public, max-age=86400'
            return resp

    response = HttpResponse(data, content_type=f.content_type)
    response['Content-Length'] = str(total_len)
    response['Accept-Ranges'] = 'bytes'
    response['ETag'] = etag
    response['Cache-Control'] = 'public, max-age=86400'
    return response
