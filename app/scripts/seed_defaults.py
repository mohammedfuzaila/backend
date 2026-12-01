"""Idempotent default portfolio seeding for CI E2E and fresh local setups."""

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models import (
    AboutSection,
    Experience,
    HeroSection,
    Project,
    SeoSettings,
    SiteSettings,
    Skill,
)


def seed_if_empty() -> None:
    with get_session_factory()() as db:
        if db.scalar(select(SiteSettings.id).limit(1)) is None:
            db.add(SiteSettings())
        if db.scalar(select(SeoSettings.id).limit(1)) is None:
            db.add(SeoSettings())
        if db.scalar(select(HeroSection.id).limit(1)) is None:
            db.add(
                HeroSection(
                    name="Anaikar Mohammed Fuzail",
                    impact_metrics=[
                        {"value": "3", "label": "Tech Internships"},
                        {"value": "2", "label": "Live SaaS Apps"},
                    ],
                )
            )
        if db.scalar(select(AboutSection.id).limit(1)) is None:
            db.add(AboutSection(bio_1="Python Full Stack Developer & AI QA Automation Lead."))
        if db.scalar(select(Skill.id).limit(1)) is None:
            db.add(Skill(name="Python", category="languages", level=92, order=1))
            db.add(Skill(name="FastAPI", category="backend", level=90, order=2))
        if db.scalar(select(Experience.id).limit(1)) is None:
            db.add(
                Experience(
                    type="work",
                    role="Software Engineer Intern",
                    company="Onsys Infotech",
                    duration="2025",
                    description="Led 4-intern Scrum team delivering web and mobile SaaS.",
                    order=1,
                )
            )
            db.add(
                Experience(
                    type="education",
                    role="Master of Computer Applications",
                    company="University",
                    duration="2024 - 2026",
                    description="Postgraduate computer applications program.",
                    order=2,
                )
            )
        if db.scalar(select(Project.id).limit(1)) is None:
            db.add(
                Project(
                    title="TokenX: Clinic Token & Live Queue Platform",
                    description="Production clinic queue & live token SaaS platform.",
                    category="saas",
                    is_featured=True,
                    tech_tags=["Python", "FastAPI", "React"],
                    order=1,
                )
            )
        db.commit()


if __name__ == "__main__":
    seed_if_empty()
    print("Default portfolio data verified.")
