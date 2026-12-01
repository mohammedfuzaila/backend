"""
Management command: setup_initial_data

Runs during build on Render to:
  1. Create Django superuser (if not exists)
  2. Create singleton model instances (Hero, About, SiteSettings, SeoSettings)
  3. Seed default data for Projects, Testimonials, Skills, Experience, Education,
     Services, Certificates, SocialLinks, and Blogs

Safe to run multiple times — uses get_or_create everywhere.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


RESUME_HERO_DEFAULTS = {
    'name': 'Anaikar Mohammed Fuzail',
    'tagline': 'Software Engineer & Python Full Stack Developer & AI QA & Playwright MCP Lead',
    'subtitle': (
        'Python Full Stack Developer and intern team lead building, testing, and deploying '
        'scalable web and mobile SaaS applications with Django, FastAPI, React.js, Capacitor, '
        'and AI-driven Playwright MCP automation.'
    ),
    'badge_text': 'Software Engineer · Open to Full-Time Roles',
    'location': 'Bengaluru, India',
    'impact_metrics': [
        {'value': '3', 'label': 'Tech Internships'},
        {'value': '2', 'label': 'Live SaaS & Play Store Apps'},
        {'value': '35%', 'label': 'Faster Load Times'},
        {'value': '4-Intern', 'label': 'Scrum Team Lead'},
    ],
    'cta_primary_text': 'Explore Projects',
    'cta_secondary_text': 'Download Resume',
    'show_open_to_work': True,
}

RESUME_ABOUT_DEFAULTS = {
    'bio_1': (
        "Python Full Stack Developer and intern team lead based in Bengaluru, India, with hands-on "
        "experience building, testing, and deploying production web and hybrid mobile applications."
    ),
    'bio_2': (
        "Skilled in Python, Django, Django REST Framework (DRF), FastAPI, Pydantic, SQLAlchemy, and React.js, "
        "with database integration across SQL Server, PostgreSQL, and MySQL. At Onsys Infotech, I led a team of "
        "4 interns through 2-week Scrum sprints to test and release two live SaaS products (TokenX and MasjidLocator) "
        "for web and Android, introducing AI-driven Playwright automation over MCP."
    ),
    'bio_3': (
        "Experienced in manual QA testing, hybrid mobile development with Capacitor and Firebase Cloud Messaging, "
        "GitHub MCP workflows, and performance optimization—achieving a 35% reduction in application loading time."
    ),
    'headline_role': 'Software Engineer | Python Full Stack Developer',
    'location': 'Bengaluru, India',
    'highlight_tags': ['Python', 'Django / DRF', 'FastAPI', 'React.js', 'Playwright MCP', 'Capacitor'],
    'skills_tagline': 'Python · Django · FastAPI · React.js · Playwright MCP · Capacitor',
    'differentiators': [
        {
            'icon': 'code',
            'title': 'Python & React Full Stack',
            'desc': 'End-to-end APIs & UIs with Django, DRF, FastAPI, SQLAlchemy & React Hooks',
        },
        {
            'icon': 'cpu',
            'title': 'AI QA & Playwright MCP',
            'desc': 'Browser automation driven by AI agents over MCP, GitHub MCP & Python scripts',
        },
        {
            'icon': 'users',
            'title': 'Scrum Lead & Hybrid Mobile',
            'desc': 'Led 4-intern 2-week Scrum sprints shipping Capacitor Android & SaaS releases',
        },
    ],
    'stats': [
        {'value': '3', 'suffix': '', 'label': 'Internships'},
        {'value': '2', 'suffix': '', 'label': 'Live SaaS Apps'},
        {'value': '35', 'suffix': '%', 'label': 'Faster Load'},
        {'value': '8.6', 'suffix': '/10', 'label': 'B.Sc GPA'},
    ],
    'achievements': [
        'Academic proficiency awards in 2024, 2025, and 2026',
        'Department Secretary, coordinating students and departmental activities',
        'Led 4-intern Scrum team shipping TokenX & MasjidLocator to Google Play',
    ],
    'languages': ['English', 'Tamil', 'Urdu', 'Hindi'],
    'projects_count': 3,
    'clients_count': 2,
    'years_experience': 2,
    'satisfaction_rate': 35,
    'show_open_to_work': True,
}


class Command(BaseCommand):
    help = 'Create initial superuser and resume-synced portfolio data'

    def add_arguments(self, parser):
        parser.add_argument(
            '--sync',
            action='store_true',
            help='Update existing singleton sections (Hero, About, SiteSettings, SeoSettings) with latest resume defaults',
        )

    def handle(self, *args, **options):
        sync = options.get('sync', False)
        User = get_user_model()

        username = os.getenv('DJANGO_SUPERUSER_USERNAME', 'admin')
        email = os.getenv('DJANGO_SUPERUSER_EMAIL', 'anaikarmohammedfuzail57@gmail.com')
        password = os.getenv('DJANGO_SUPERUSER_PASSWORD')

        if not password:
            self.stdout.write(self.style.WARNING('DJANGO_SUPERUSER_PASSWORD not set — skipping superuser creation'))
        elif not User.objects.filter(username=username).exists():
            User.objects.create_superuser(username=username, email=email, password=password)
            self.stdout.write(self.style.SUCCESS(f'Superuser "{username}" created'))
        else:
            self.stdout.write(self.style.WARNING(f'Superuser "{username}" already exists — skipping'))

        from api.models import (
            AboutSection, BlogPost, Certificate, Experience, HeroSection,
            Project, SeoSettings, Service, SiteSettings, Skill, SocialLink,
            Testimonial,
        )

        hero, created = HeroSection.objects.get_or_create(id=1, defaults=RESUME_HERO_DEFAULTS)
        if not created and sync:
            for k, v in RESUME_HERO_DEFAULTS.items():
                setattr(hero, k, v)
            hero.save()
        self.stdout.write(self.style.SUCCESS('HeroSection created') if created else self.style.WARNING('HeroSection synced' if sync else 'HeroSection exists — skipping'))

        about, created = AboutSection.objects.get_or_create(id=1, defaults=RESUME_ABOUT_DEFAULTS)
        if not created and sync:
            for k, v in RESUME_ABOUT_DEFAULTS.items():
                setattr(about, k, v)
            about.save()
        self.stdout.write(self.style.SUCCESS('AboutSection created') if created else self.style.WARNING('AboutSection synced' if sync else 'AboutSection exists — skipping'))

        site_defaults = {
            'maintenance_mode': False,
            'show_education': True,
            'contact_email': 'anaikarmohammedfuzail57@gmail.com',
            'contact_phone': '+91 8870539407',
            'contact_location': 'Bengaluru, India',
            'availability_text': 'Open for Software Engineer & Python Full Stack roles',
            'footer_bio': 'Software Engineer & Python Full Stack Developer building scalable web, mobile, and AI-automated systems.',
        }
        site_obj, created = SiteSettings.objects.get_or_create(id=1, defaults=site_defaults)
        if not created and sync:
            for k, v in site_defaults.items():
                setattr(site_obj, k, v)
            site_obj.save()
        self.stdout.write(self.style.SUCCESS('SiteSettings created') if created else self.style.WARNING('SiteSettings synced' if sync else 'SiteSettings exists — skipping'))

        _, created = SeoSettings.objects.get_or_create(
            id=1,
            defaults={
                'meta_title': 'Anaikar Mohammed Fuzail | Software Engineer & Python Full Stack Developer',
                'meta_description': (
                    'Portfolio of Anaikar Mohammed Fuzail — Software Engineer and Python Full Stack Developer '
                    'specializing in Django, FastAPI, React.js, Capacitor, and Playwright MCP automation.'
                ),
                'keywords': 'Anaikar Mohammed Fuzail, Python Full Stack Developer, Django, FastAPI, React.js, Playwright MCP, Software Engineer, Bengaluru',
            },
        )
        self.stdout.write(self.style.SUCCESS('SeoSettings created') if created else self.style.WARNING('SeoSettings exists — skipping'))

        projects = [
            {
                'title': 'TokenX: Clinic Token & Live Queue Platform',
                'role_label': 'Lead QA & Full Stack Intern · Onsys Infotech',
                'description': 'Live SaaS clinic token and real-time queue platform for web and Android (Google Play) with background notification queuing.',
                'long_description': (
                    'Coordinated end-to-end testing and production rollout of TokenX across the Host app, User app, and API repositories. '
                    'Verified the background notification queue move in staging (retries, failure logs, Notification Queue dashboard) so clinic '
                    'staff no longer wait on message sends when starting a shift.'
                ),
                'highlights': [
                    'Coordinated testing of the background notification queue rollout so clinic staff never wait on message sends',
                    'Organized end-to-end intern test passes across Host app, User app, and API, tracking every defect to closure',
                    'Verified retry mechanisms, failure logs, and Notification Queue UI in staging before production release',
                    'Reviewed intern pull requests across Host, User, and API repositories for UI consistency',
                ],
                'tech_tags': ['ASP.NET Core (.NET 10)', 'EF Core', 'SQL Server', 'FCM', 'Python Automation', 'QA Testing', 'Capacitor'],
                'category': 'saas',
                'live_url': 'https://tokenx.in',
                'play_store_url': 'https://play.google.com/store/search?q=TokenX&c=apps',
                'github_url': '',
                'is_featured': True,
                'order': 1,
            },
            {
                'title': 'MasjidLocator: Deen Companion',
                'role_label': 'Full Stack & Mobile QA Intern · Onsys Infotech',
                'description': 'Location-based Mosque Locator, Prayer Timings, Hijri Calendar, and offline-first Android companion on web and Google Play.',
                'long_description': (
                    'Built key user-facing modules and led automated Playwright MCP and Android offline QA verification prior to every Google Play '
                    'Store release. Implemented Prayer Timings, Hijri Calendar, next-jama\'ah tracking, and interactive OpenStreetMap locator.'
                ),
                'highlights': [
                    'Built location-based Mosque Locator with interactive map view (Leaflet, OpenStreetMap) and nearest-first results',
                    'Built Prayer Timings and Hijri Calendar features including next-jama\'ah times for followed masjids',
                    'Ran Playwright UI automation via MCP and verified Admin console feature flags before each Play Store release',
                    'Tested Android offline mode: saved pages, offline banner, and syncing queued updates back online',
                ],
                'tech_tags': ['ASP.NET Core (.NET 10)', 'ASP.NET Web Forms', 'JWT', 'SQL Server', 'Leaflet / OpenStreetMap', 'Capacitor', 'Playwright MCP'],
                'category': 'saas',
                'live_url': 'https://masjidlocator.in',
                'play_store_url': 'https://play.google.com/store/search?q=MasjidLocator&c=apps',
                'github_url': '',
                'is_featured': True,
                'order': 2,
            },
            {
                'title': 'Dreamy Delight: Homemade Cake Platform',
                'role_label': 'Personal Full Stack Project',
                'description': 'Responsive bakery storefront presenting 20+ cake categories powered by React.js, Python, Django REST Framework, and JWT.',
                'long_description': (
                    'Full-stack bakery ordering and showcase platform connecting a React.js frontend to a Django REST API backend serving '
                    'structured JSON product and category catalogs across mobile and desktop.'
                ),
                'highlights': [
                    'Built a responsive bakery website presenting 20+ cake categories with dynamic product listings',
                    'Developed a React.js frontend and Django REST backend serving product and category data as JSON',
                    'Integrated JWT-secured endpoints and adaptive mobile/desktop browsing layouts',
                ],
                'tech_tags': ['React.js', 'Python', 'Django', 'Django ORM', 'REST APIs', 'JWT'],
                'category': 'fullstack',
                'live_url': 'https://mydreamydelight.in',
                'play_store_url': '',
                'github_url': 'https://github.com/mohammedfuzaila/DREAMY-DELIGHT',
                'is_featured': True,
                'order': 3,
            },
        ]
        for p in projects:
            Project.objects.get_or_create(title=p['title'], defaults=p)

        skills = [
            {'name': 'Python', 'category': 'languages', 'level': 92, 'order': 1},
            {'name': 'JavaScript', 'category': 'languages', 'level': 88, 'order': 2},
            {'name': 'SQL', 'category': 'languages', 'level': 86, 'order': 3},
            {'name': 'Java', 'category': 'languages', 'level': 78, 'order': 4},
            {'name': 'HTML5', 'category': 'languages', 'level': 95, 'order': 5},
            {'name': 'CSS3', 'category': 'languages', 'level': 92, 'order': 6},

            {'name': 'Django', 'category': 'backend', 'level': 90, 'order': 10},
            {'name': 'Django REST Framework', 'category': 'backend', 'level': 90, 'order': 11},
            {'name': 'FastAPI', 'category': 'backend', 'level': 84, 'order': 12},
            {'name': 'Pydantic', 'category': 'backend', 'level': 82, 'order': 13},
            {'name': 'SQLAlchemy', 'category': 'backend', 'level': 80, 'order': 14},
            {'name': 'JWT Auth', 'category': 'backend', 'level': 88, 'order': 15},

            {'name': 'React.js', 'category': 'frontend', 'level': 90, 'order': 20},
            {'name': 'React Hooks', 'category': 'frontend', 'level': 88, 'order': 21},
            {'name': 'Tailwind CSS', 'category': 'frontend', 'level': 88, 'order': 22},
            {'name': 'Bootstrap', 'category': 'frontend', 'level': 85, 'order': 23},
            {'name': 'Responsive Design', 'category': 'frontend', 'level': 92, 'order': 24},

            {'name': 'PostgreSQL', 'category': 'database', 'level': 84, 'order': 30},
            {'name': 'SQL Server', 'category': 'database', 'level': 82, 'order': 31},
            {'name': 'MySQL', 'category': 'database', 'level': 82, 'order': 32},

            {'name': 'Playwright', 'category': 'ai_qa', 'level': 88, 'order': 40},
            {'name': 'MCP', 'category': 'ai_qa', 'level': 88, 'order': 41},
            {'name': 'GitHub MCP', 'category': 'ai_qa', 'level': 86, 'order': 42},
            {'name': 'Custom Agent Skills', 'category': 'ai_qa', 'level': 86, 'order': 43},
            {'name': 'Python Automation', 'category': 'ai_qa', 'level': 88, 'order': 44},
            {'name': 'Android QA Testing', 'category': 'ai_qa', 'level': 85, 'order': 45},

            {'name': 'Capacitor', 'category': 'mobile', 'level': 82, 'order': 50},
            {'name': 'Android Studio', 'category': 'mobile', 'level': 78, 'order': 51},
            {'name': 'Firebase Cloud Messaging', 'category': 'mobile', 'level': 80, 'order': 52},

            {'name': 'Git & GitHub Projects', 'category': 'tools', 'level': 90, 'order': 60},
            {'name': 'Postman', 'category': 'tools', 'level': 88, 'order': 61},
            {'name': 'Netlify / Vercel / Render', 'category': 'tools', 'level': 88, 'order': 62},
            {'name': 'Agile / Scrum', 'category': 'tools', 'level': 88, 'order': 63},
        ]
        for s in skills:
            Skill.objects.get_or_create(name=s['name'], defaults=s)

        experiences = [
            {
                'type': 'work',
                'role': 'Software Engineer Lead Intern',
                'company': 'Onsys Infotech',
                'duration': 'Aug 2026 – Nov 2026',
                'location': 'Bengaluru, India',
                'description': (
                    'Led a team of 4 interns through 2-week Scrum sprints to build, test, and ship two live SaaS '
                    'products (TokenX & MasjidLocator) across web and Android.'
                ),
                'achievements': [
                    'Led a team of 4 interns in 2-week Scrum sprints: ran daily stand-ups, triaged GitHub Issues, and reviewed PRs before staging',
                    'Planned and led end-to-end testing of TokenX, including the background notification queue rollout, turning critical defects into prioritized GitHub Issues',
                    'Set up Playwright UI automation run by AI agents over MCP so any sprint task could be tested asynchronously, plus Python automation scripts',
                    'Brought GitHub MCP and custom agent skills into the team workflow for issue pickup, bug fixes, reviews, and task updates',
                ],
                'order': 1,
            },
            {
                'type': 'work',
                'role': 'React.js Developer Intern',
                'company': 'Colan InfoTech',
                'duration': 'Mar 2026 – Jun 2026',
                'location': 'Chennai, India',
                'description': (
                    'Built modular React.js component libraries and responsive web interfaces integrated with RESTful APIs '
                    'in an Agile engineering team.'
                ),
                'achievements': [
                    'Developed reusable, modular React.js components with React Hooks, keeping UI consistent across screens',
                    'Built responsive interfaces with JavaScript, HTML5, and CSS3 for desktop and mobile',
                    'Integrated RESTful APIs to fetch, process, and display application data',
                    'Took part in code reviews and sprint planning with senior developers in an Agile team',
                ],
                'order': 2,
            },
            {
                'type': 'work',
                'role': 'Full Stack Python Developer & Agentic AI Intern',
                'company': 'AspiraSys',
                'duration': 'Aug 2025 – Feb 2026',
                'location': 'Pernambut, India',
                'description': (
                    'Designed and integrated Django REST Framework APIs with React.js frontends and deployed production '
                    'builds across Netlify, Vercel, and Render.'
                ),
                'achievements': [
                    'Designed and integrated 10+ REST API endpoints with Django REST Framework for frontend-backend communication',
                    'Optimized application performance for a reported 35% reduction in loading time',
                    'Connected React.js frontends to Django backends and deployed builds to Netlify, Vercel, and Render',
                    'Used Git and GitHub for version control with hands-on AI-assisted development in Agile workflows',
                ],
                'order': 3,
            },
            {
                'type': 'education',
                'role': 'Master of Computer Applications (MCA)',
                'company': 'University of Madras, IDE',
                'duration': '2026 – Present',
                'location': 'Chennai, India',
                'description': 'Pursuing postgraduate studies in computer applications, distributed systems, and advanced software engineering.',
                'achievements': ['Advanced Software Engineering & Distributed Systems'],
                'order': 4,
            },
            {
                'type': 'education',
                'role': 'B.Sc. Computer Science (GPA 8.6 / 10)',
                'company': 'Islamiah College (Autonomous)',
                'duration': '2023 – 2026',
                'location': 'Vaniyambadi, Tamil Nadu',
                'description': 'Graduated with 8.6 / 10 GPA with strong foundation in programming, databases, and web technologies.',
                'achievements': [
                    'Coursework: Data Structures, Database Management, Object-Oriented Programming, Web Technologies, Software Engineering',
                    'Academic proficiency awards in 2024, 2025, and 2026',
                    'Department Secretary, coordinating students and departmental activities',
                ],
                'order': 5,
            },
        ]
        for e in experiences:
            Experience.objects.get_or_create(role=e['role'], company=e['company'], defaults=e)

        certificates = [
            {'title': 'React.js Developer', 'issuer': 'Colan InfoTech', 'date': '2026', 'order': 1},
            {'title': 'Full Stack Web Development: JavaScript, React.js and Django', 'issuer': 'AspiraSys', 'date': '2026', 'order': 2},
            {'title': 'Web Development, AI Tools and Deployment Platforms', 'issuer': 'AspiraSys', 'date': '2025', 'order': 3},
        ]
        for c in certificates:
            Certificate.objects.get_or_create(title=c['title'], issuer=c['issuer'], defaults=c)

        services = [
            {
                'title': 'Python & Django / FastAPI Backends',
                'description': 'Scalable RESTful APIs with Django REST Framework, FastAPI, Pydantic, SQLAlchemy, and JWT authentication.',
                'icon': 'server',
                'features': ['Django & DRF', 'FastAPI & Pydantic', 'SQLAlchemy / ORM', 'JWT Security'],
                'order': 1,
            },
            {
                'title': 'React.js & Modern Frontend Systems',
                'description': 'Reusable React Hooks component architectures, responsive layouts, and performance-tuned web interfaces.',
                'icon': 'monitor',
                'features': ['React.js & Hooks', 'Tailwind / Bootstrap', 'REST Integration', '35% Faster Loads'],
                'order': 2,
            },
            {
                'title': 'AI QA & Playwright MCP Automation',
                'description': 'End-to-end browser automation powered by AI agents over MCP, GitHub MCP workflows, and Python scripts.',
                'icon': 'code',
                'features': ['Playwright over MCP', 'GitHub MCP & Skills', 'Python Automation', 'Manual & Regression QA'],
                'order': 3,
            },
            {
                'title': 'Hybrid Mobile Apps (Capacitor & FCM)',
                'description': 'Cross-platform Android apps built with Capacitor, offline caching/sync, and Firebase Cloud Messaging.',
                'icon': 'globe',
                'features': ['Capacitor Android', 'Offline Mode & Sync', 'FCM Notifications', 'Google Play Releases'],
                'order': 4,
            },
            {
                'title': 'Database Architecture & Tuning',
                'description': 'Reliable relational modeling, migrations, and query optimization across PostgreSQL, SQL Server, and MySQL.',
                'icon': 'trending-up',
                'features': ['PostgreSQL', 'SQL Server', 'MySQL', 'Query Optimization'],
                'order': 5,
            },
            {
                'title': 'Agile Scrum & Team Leadership',
                'description': '2-week sprint planning, daily stand-ups, GitHub Issues triage, and pull request reviews across repositories.',
                'icon': 'pen-tool',
                'features': ['2-Week Scrum Sprints', 'GitHub Projects & PRs', 'Defect Triage', 'Multi-Repo Releases'],
                'order': 6,
            },
        ]
        for s in services:
            Service.objects.get_or_create(title=s['title'], defaults=s)

        testimonials = [
            {'name': 'Onsys Engineering Lead', 'role': 'Product & Engineering', 'company': 'Onsys Infotech', 'message': 'Fuzail stepped up to lead 4 interns through tight 2-week Scrum sprints and brought Playwright MCP automation that accelerated our TokenX and MasjidLocator releases.', 'rating': 5, 'order': 1},
            {'name': 'AspiraSys Mentors', 'role': 'Management', 'company': 'AspiraSys IT Foundation', 'message': 'During his tenure, he demonstrated excellent full-stack execution with Django REST and React.js, cutting application load time by 35% and mentoring peers.', 'rating': 5, 'order': 2},
            {'name': 'Colan InfoTech Team', 'role': 'Frontend Engineering', 'company': 'Colan InfoTech', 'message': 'Delivered clean, reusable React.js components with Hooks and collaborated effectively during sprint planning and code reviews.', 'rating': 5, 'order': 3},
        ]
        for t in testimonials:
            Testimonial.objects.get_or_create(name=t['name'], defaults=t)

        socials = [
            {'platform': 'GitHub', 'url': 'https://github.com/mohammedfuzaila', 'icon': 'github', 'order': 1},
            {'platform': 'LinkedIn', 'url': 'https://www.linkedin.com/in/anaikar-mohammed-fuzail-6738462a4', 'icon': 'linkedin', 'order': 2},
            {'platform': 'Email', 'url': 'mailto:anaikarmohammedfuzail57@gmail.com', 'icon': 'mail', 'order': 3},
            {'platform': 'Phone', 'url': 'https://phone.local/%2B918870539407', 'icon': 'phone', 'order': 4},
        ]
        for sc in socials:
            SocialLink.objects.get_or_create(platform=sc['platform'], defaults=sc)

        blogs = [
            {
                'title': 'AI-Driven Playwright Testing Over MCP in 2-Week Scrum Sprints',
                'slug': 'playwright-mcp-scrum-automation',
                'excerpt': 'How we integrated Playwright UI automation with Model Context Protocol (MCP) and GitHub MCP to test sprint tasks asynchronously.',
                'content': '## Why Playwright + MCP?\n\nTesting fast-moving SaaS releases across web and Android requires repeatable end-to-end checks.\n\nBy connecting Playwright UI automation to AI agents over MCP and integrating GitHub MCP for issue triage, every sprint task could be verified asynchronously before staging.',
                'tags': ['Playwright', 'MCP', 'AI Automation', 'QA'],
                'category': 'AI & QA',
                'read_time': 6,
                'is_published': True,
            },
            {
                'title': 'Cutting React + Django Application Load Times by 35%',
                'slug': 'react-django-35-percent-faster',
                'excerpt': 'Practical API payload shaping, query optimization, and frontend code-splitting techniques for Django REST + React apps.',
                'content': '## Measuring Before Optimizing\n\nIn full-stack React + Django applications, most perceived latency comes from oversized initial bundles and chatty API waterfalls.\n\nConsolidating bootstrap requests, indexing SQL queries, and lazy-loading non-critical routes reduced load times by 35%.',
                'tags': ['Python', 'Django', 'React.js', 'Performance'],
                'category': 'Engineering',
                'read_time': 7,
                'is_published': True,
            },
            {
                'title': 'Shipping Hybrid Android SaaS Apps with Capacitor & Background Queues',
                'slug': 'capacitor-android-background-queues',
                'excerpt': 'Lessons from testing offline sync, Firebase Cloud Messaging, and background notification queues for live Google Play releases.',
                'content': '## Reliable Mobile + Queue Rollouts\n\nWhen moving notifications to a background queue, staging verification of retries, failure logs, and offline device sync prevents production regressions.',
                'tags': ['Capacitor', 'Android', 'FCM', 'SaaS'],
                'category': 'Mobile & SaaS',
                'read_time': 5,
                'is_published': True,
            },
        ]
        for b in blogs:
            BlogPost.objects.get_or_create(slug=b['slug'], defaults=b)

        self.stdout.write(self.style.SUCCESS('\nResume-synced portfolio setup complete!'))
