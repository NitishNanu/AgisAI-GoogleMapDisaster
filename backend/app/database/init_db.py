"""
RescueNet AI — Database Initialization and Auto-Bootstrap.
"""

import os

import structlog
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database.base import Base
from app.core.database.session import SessionLocal, engine
from app.modules.analytics.models import AnalyticsReport, SystemMetricSnapshot  # noqa: F401
from app.modules.auth.models import User
from app.modules.incident.models import (  # noqa: F401
    EscalationProposal,
    FieldIntelligence,
    Incident,
    IncidentUpdateLog,
)

logger = structlog.get_logger("aegis_ai.database")


def init_db(db: Session | None = None):
    from app.core.config.settings import settings

    if settings.ENVIRONMENT in ("testing", "test") and db is None:
        return

    close_on_exit = False
    try:
        if db is None:
            # PostGIS extension must be installed by a DB superuser.
            # We attempt creation here as a convenience for fresh dev databases;
            # in production the DBA pre-installs it, so a failure here is non-fatal.
            with engine.begin() as connection:
                try:
                    connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                    logger.info("postgis_extension_verified")
                except Exception as ext_err:
                    logger.warning(
                        "postgis_extension_unavailable",
                        reason=str(ext_err),
                        hint="Ensure PostGIS is installed and the DB user has SUPERUSER or extension privileges.",
                    )

            Base.metadata.create_all(bind=engine)
            logger.info("database_tables_verified")

            # Bootstrap admin user from environment variables only
            db = SessionLocal()
            close_on_exit = True
        try:
            from app.core.config.settings import settings
            from app.core.security.jwt import hash_password

            admin_email = os.getenv("INITIAL_ADMIN_EMAIL") or settings.INITIAL_ADMIN_EMAIL
            admin_password = os.getenv("INITIAL_ADMIN_PASSWORD") or settings.INITIAL_ADMIN_PASSWORD

            if not admin_email or not admin_password:
                if settings.ENVIRONMENT == "development":
                    admin_email = admin_email or "admin@aegisai.io"
                    admin_password = admin_password or "Admin@Aegis2026!"
                else:
                    logger.warning(
                        "initial_admin_seeding_skipped",
                        reason="INITIAL_ADMIN_EMAIL or INITIAL_ADMIN_PASSWORD missing in non-development environment; skipping admin bootstrap.",
                    )

            if admin_email and admin_password:
                existing_admin = db.query(User).filter(User.email == admin_email).first()
                if existing_admin:
                    existing_admin.password_hash = hash_password(admin_password)
                    existing_admin.role = "ADMIN"
                    existing_admin.is_active = True
                else:
                    new_admin = User(
                        name="System Administrator",
                        email=admin_email,
                        password_hash=hash_password(admin_password),
                        role="ADMIN",
                        is_active=True,
                    )
                    db.add(new_admin)
                db.commit()
                logger.info("bootstrap_admin_verified", email=admin_email)
        except Exception as user_err:
            db.rollback()
            logger.error("bootstrap_users_failed", error=str(user_err))
        finally:
            if close_on_exit and db is not None:
                db.close()

        # Note: Startup auto-seeding is intentionally disabled so completed/resolved incidents
        # are not overwritten on restart. Demo data is seeded on demand when a new user registers.
        logger.info("startup_db_initialized_clean")

    except Exception as e:
        import traceback
        traceback.print_exc()
        logger.error("database_initialization_failed", error=str(e))
