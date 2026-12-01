from datetime import datetime
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    AboutSection, BlogPost, ContactMessage, HeroSection, MediaFile, Project,
    SiteSettings, SiteVisit, Skill,
)

User = get_user_model()


class PortfolioAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_superuser(
            username='testadmin',
            email='admin@example.com',
            password='StrongPassword123!',
        )
        self.hero = HeroSection.objects.create(
            name='Test Dev',
            tagline='Full Stack & AI',
            subtitle='Building reliable apps',
        )
        self.about = AboutSection.objects.create(bio_1='Bio paragraph 1')
        self.settings = SiteSettings.objects.create()
        self.skill = Skill.objects.create(name='Django', category='backend', level=90)
        self.project = Project.objects.create(
            title='Portfolio App',
            description='Short desc',
            category='fullstack',
            is_featured=True,
        )
        self.published_blog = BlogPost.objects.create(
            title='Published Post',
            slug='published-post',
            content='Hello world',
            is_published=True,
        )
        self.draft_blog = BlogPost.objects.create(
            title='Draft Post',
            slug='draft-post',
            content='Secret draft',
            is_published=False,
        )

    def test_health_check_redaction_and_bootstrap_cache_invalidation(self):
        # Public health check should not expose DB engine or table details
        res = self.client.get('/api/health/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['database'], 'connected')
        self.assertNotIn('db_engine', res.data)

        # Authenticated admin gets full diagnostics
        self.client.force_authenticate(user=self.admin)
        admin_health = self.client.get('/api/health/')
        self.assertEqual(admin_health.status_code, status.HTTP_200_OK)
        self.assertIn('db_engine', admin_health.data)
        self.client.force_authenticate(user=None)

        boot = self.client.get('/api/portfolio/')
        self.assertEqual(boot.status_code, status.HTTP_200_OK)
        self.assertEqual(boot.data['hero']['name'], 'Test Dev')
        self.assertEqual(len(boot.data['blogs']), 1)

        # Updating a project should invalidate the bootstrap cache
        Project.objects.create(title='Second App', description='Desc 2', category='web')
        boot2 = self.client.get('/api/portfolio/')
        self.assertEqual(len(boot2.data['projects']), 2)

    def test_public_read_only_and_admin_write_protection(self):
        res_create = self.client.post('/api/projects/', {'title': 'Hack', 'description': 'x'})
        self.assertEqual(res_create.status_code, status.HTTP_401_UNAUTHORIZED)

        res_msgs = self.client.get('/api/contact/')
        self.assertEqual(res_msgs.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.admin)
        res_admin_create = self.client.post(
            '/api/projects/',
            {'title': 'New Project', 'description': 'Desc', 'category': 'web'},
            format='json',
        )
        self.assertEqual(res_admin_create.status_code, status.HTTP_201_CREATED)

        res_stats = self.client.get('/api/admin/stats/')
        self.assertEqual(res_stats.status_code, status.HTTP_200_OK)
        self.assertEqual(res_stats.data['total_projects'], 2)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_contact_form_and_honeypot(self):
        # Bot filling hidden website field gets silent 201 without saving
        bot_res = self.client.post(
            '/api/contact/',
            {
                'name': 'SpamBot',
                'email': 'bot@spam.example',
                'subject': 'Buy links',
                'message': 'Spam',
                'website': 'http://spam.example',
            },
            format='json',
        )
        self.assertEqual(bot_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ContactMessage.objects.count(), 0)

        # Real submission saves
        res = self.client.post(
            '/api/contact/',
            {
                'name': 'Alice',
                'email': 'alice@example.com',
                'subject': 'Hello',
                'message': 'Great portfolio!',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['is_read'], False)
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_analytics_events_and_dashboard_stats(self):
        now = timezone.now()
        last_year = timezone.make_aware(datetime(now.year - 1, now.month, 15, 12, 0))
        v_old = SiteVisit.objects.create()
        SiteVisit.objects.filter(pk=v_old.pk).update(timestamp=last_year)

        self.client.post('/api/visit/', {'path': '/'}, format='json')
        self.client.post('/api/track/', {'event_type': 'resume_download', 'label': 'hero'}, format='json')
        self.client.post(
            '/api/track/',
            {'event_type': 'project_open', 'label': 'Portfolio App', 'target_id': self.project.id},
            format='json',
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.get('/api/admin/stats/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['chartData'][-1]['views'], 1)
        self.assertEqual(res.data['resume_downloads'], 1)
        self.assertEqual(res.data['project_clicks'], 1)
        self.assertEqual(res.data['top_projects'][0]['label'], 'Portfolio App')

    def test_media_file_serving_with_range_cache_and_etag(self):
        MediaFile.objects.create(
            name='test/hello.txt',
            content=b'0123456789abcdef',
            content_type='text/plain',
        )
        res = self.client.get('/api/media/test/hello.txt')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res['Accept-Ranges'], 'bytes')
        self.assertIn('Cache-Control', res)
        self.assertIn('ETag', res)

        # Partial byte range
        res_range = self.client.get('/api/media/test/hello.txt', HTTP_RANGE='bytes=2-5')
        self.assertEqual(res_range.status_code, 206)
        self.assertEqual(res_range.content, b'2345')
        self.assertEqual(res_range['Content-Range'], 'bytes 2-5/16')

        res_304 = self.client.get('/api/media/test/hello.txt', HTTP_IF_NONE_MATCH=res['ETag'])
        self.assertEqual(res_304.status_code, 304)

        res_404 = self.client.get('/api/media/nonexistent.png')
        self.assertEqual(res_404.status_code, 404)

    def test_upload_validation_rejects_invalid_extension(self):
        self.client.force_authenticate(user=self.admin)
        bad_file = SimpleUploadedFile('malware.exe', b'MZ...', content_type='application/octet-stream')
        res = self.client.patch('/api/hero/', {'profile_image': bad_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_blacklists_token_and_change_password(self):
        refresh = RefreshToken.for_user(self.admin)
        res_out = self.client.post('/api/auth/logout/', {'refresh': str(refresh)}, format='json')
        self.assertEqual(res_out.status_code, status.HTTP_200_OK)

        # Blacklisted refresh token can no longer refresh
        res_refresh = self.client.post('/api/auth/refresh/', {'refresh': str(refresh)}, format='json')
        self.assertEqual(res_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.admin)
        res_pw = self.client.post(
            '/api/auth/change-password/',
            {'current_password': 'StrongPassword123!', 'new_password': 'NewStrongPassword456!'},
            format='json',
        )
        self.assertEqual(res_pw.status_code, status.HTTP_200_OK)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('NewStrongPassword456!'))

    def test_sitemap_and_robots_txt(self):
        sitemap = self.client.get('/api/sitemap.xml')
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn(b'/blog/published-post', sitemap.content)
        self.assertNotIn(b'/blog/draft-post', sitemap.content)
        self.assertIn(f'/projects/{self.project.id}'.encode(), sitemap.content)

        robots = self.client.get('/api/robots.txt')
        self.assertEqual(robots.status_code, 200)
        self.assertIn(b'Disallow: /admin', robots.content)
