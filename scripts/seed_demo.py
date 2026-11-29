#!/usr/bin/env python3
"""
AegisAI Demo Data Seeder (scripts/seed_demo.py)

Idempotent demo data provisioning script for local development.
- Seeds demo users (ADMIN, COMMANDER, DISPATCHER, CITIZEN) ONLY when ENVIRONMENT == 'development'.
- Passwords and usernames are drawn from environment variables (DEMO_PASSWORD, etc.).
- Safe to run on empty databases (creates tables if missing, with SQLite compatibility).
- Idempotent: can be run repeatedly without duplicating or corrupting records.
"""

import os
import sys
from pathlib import Path

# Add backend directory to sys.path so app modules are resolvable
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure minimal dev environment fallback for standalone CLI execution
if "SECRET_KEY" not in os.environ:
    os.environ["SECRET_KEY"] = "dev-secret-key-aegisai-local-demo-32chars!"
if "ENVIRONMENT" not in os.environ:
    os.environ["ENVIRONMENT"] = "development"

# Strict safety check: refuse execution in non-development environments
current_env = os.environ.get("ENVIRONMENT", "development")
if current_env.lower() != "development":
    print(f"[!] REFUSED: seed_demo.py is strictly restricted to development environments. Current ENVIRONMENT='{current_env}'. Seeding aborted; 0 records created.")
    sys.exit(1)

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config.settings import settings
from app.core.database.session import Base, engine
from app.core.security.jwt import hash_password
from app.modules.auth.models import User
from app.modules.hospital.models import Hospital
from app.modules.incident.models import Incident
from app.modules.notification.models import Alert
from app.modules.resource.models import RescueTeam, Shelter

# Setup SQLite dialect compilation compatibility if running against SQLite
target_db_url = os.getenv("DATABASE_URL") or settings.DATABASE_URL
if target_db_url.startswith("sqlite"):
    from sqlalchemy.dialects.postgresql import ARRAY, JSONB
    from sqlalchemy.ext.compiler import compiles

    @compiles(JSONB, "sqlite")
    def _compile_jsonb(type_, compiler, **kw):
        return "JSON"

    @compiles(ARRAY, "sqlite")
    def _compile_array(type_, compiler, **kw):
        return "JSON"

    try:
        import geoalchemy2.admin.dialects.sqlite as sqlite_admin
        from geoalchemy2.types import Geography, Geometry

        @compiles(Geometry, "sqlite")
        @compiles(Geography, "sqlite")
        def _compile_geom(type_, compiler, **kw):
            return "TEXT"

        # Stub out SQLite spatial index creation to prevent "no such function: CreateSpatialIndex"
        sqlite_admin.create_spatial_index = lambda *args, **kwargs: None
    except ImportError:
        pass

    target_engine = create_engine(target_db_url, connect_args={"check_same_thread": False})

    @event.listens_for(target_engine, "connect")
    def register_sqlite_spatial_stubs(dbapi_connection, connection_record):
        dbapi_connection.create_function("ST_GeogFromText", 1, lambda x: x)
        dbapi_connection.create_function("ST_GeomFromText", 1, lambda x: x)
        dbapi_connection.create_function("ST_AsText", 1, lambda x: str(x) if x else None)
        dbapi_connection.create_function("AsBinary", 1, lambda x: x.encode() if isinstance(x, str) else x)
        dbapi_connection.create_function("ST_AsBinary", 1, lambda x: x.encode() if isinstance(x, str) else x)
        dbapi_connection.create_function("ST_AsGeoJSON", 1, lambda x: str(x) if x else None)
        dbapi_connection.create_function("ST_Distance", 2, lambda a, b: 0.0)
        dbapi_connection.create_function("ST_DWithin", 3, lambda a, b, c: 1)
else:
    target_engine = engine

TargetSessionLocal = sessionmaker(bind=target_engine, autocommit=False, autoflush=False)


def seed_demo_data(db_session=None) -> dict[str, int]:
    """
    Idempotently seeds baseline demo data into the active database.
    Returns counts of newly created records.
    """
    env = os.getenv("ENVIRONMENT", settings.ENVIRONMENT)
    if env.lower() != "development":
        print(f"[!] REFUSED: seed_demo.py is strictly restricted to development environments. Current ENVIRONMENT='{env}'. Seeding aborted; 0 records created.")
        return {"users": 0, "hospitals": 0, "teams": 0, "shelters": 0, "incidents": 0, "alerts": 0}
    print(f"[*] Running seed_demo.py in ENVIRONMENT='{env}'...")

    # Ensure tables exist (safe for empty databases)
    Base.metadata.create_all(bind=target_engine)

    close_on_finish = False
    if db_session is None:
        db = TargetSessionLocal()
        close_on_finish = True
    else:
        db = db_session

    counts = {"users": 0, "hospitals": 0, "teams": 0, "shelters": 0, "incidents": 0, "alerts": 0}

    try:
        # 1. DEMO USERS (Gated to development environment only)
        if env.lower() == "development":
            demo_password = os.getenv("DEMO_PASSWORD", "AegisDemo@2026")
            hashed_pwd = hash_password(demo_password)

            demo_users = [
                {"email": os.getenv("DEMO_ADMIN_EMAIL", "admin@aegis.local"), "name": "System Admin", "role": "ADMIN"},
                {"email": os.getenv("DEMO_COMMANDER_EMAIL", "commander@aegis.local"), "name": "Field Commander", "role": "COMMANDER"},
                {"email": os.getenv("DEMO_DISPATCHER_EMAIL", "dispatcher@aegis.local"), "name": "Central Dispatcher", "role": "DISPATCHER"},
                {"email": os.getenv("DEMO_RESPONDER_EMAIL", "responder1@aegis.local"), "name": "Field Responder Alpha", "role": "RESPONDER"},
                {"email": "responder2@aegis.local", "name": "Field Responder Bravo", "role": "RESPONDER"},
                {"email": os.getenv("DEMO_CITIZEN_EMAIL", "citizen@aegis.local"), "name": "Resident Citizen", "role": "CITIZEN"},
            ]

            for u_data in demo_users:
                user = db.query(User).filter_by(email=u_data["email"]).first()
                if not user:
                    user = User(
                        email=u_data["email"],
                        name=u_data["name"],
                        role=u_data["role"],
                        password_hash=hashed_pwd,
                        is_active=True,
                    )
                    db.add(user)
                    counts["users"] += 1
                else:
                    user.password_hash = hashed_pwd
                    user.role = u_data["role"]
                    user.is_active = True
            db.commit()
            print(f"[+] Demo users seeded/verified: {counts['users']} new, total checked: {len(demo_users)}")
        else:
            print("[!] Non-development environment detected. Demo user seeding SKIPPED for security.")

        # Reporter ID for incidents
        admin_user = db.query(User).filter(User.role == "ADMIN").first()
        reporter_id = admin_user.id if admin_user else 1

        # 2. HOSPITALS (Idempotent by name)
        sample_hospitals = [
            {"name": "AIIMS Emergency Trauma Centre", "latitude": 28.5672, "longitude": 77.2100, "total_beds": 250, "available_beds": 42, "icu_capacity": 30, "available_icu": 6, "is_operational": True, "address": "Sri Aurobindo Marg, Ansari Nagar, New Delhi", "emergency_contact": "+91-11-26588500"},
            {"name": "Safdarjung Hospital Emergency", "latitude": 28.5704, "longitude": 77.2081, "total_beds": 180, "available_beds": 28, "icu_capacity": 20, "available_icu": 4, "is_operational": True, "address": "Ring Road, Opposite AIIMS, New Delhi", "emergency_contact": "+91-11-26165060"},
            {"name": "Max Super Speciality Hospital Saket", "latitude": 28.5273, "longitude": 77.2148, "total_beds": 200, "available_beds": 55, "icu_capacity": 25, "available_icu": 8, "is_operational": True, "address": "1, 2 Press Enclave Road, Saket, New Delhi", "emergency_contact": "+91-11-26515050"},
            {"name": "Apollo Hospitals Sarita Vihar", "latitude": 28.5412, "longitude": 77.2831, "total_beds": 220, "available_beds": 35, "icu_capacity": 28, "available_icu": 5, "is_operational": True, "address": "Delhi Mathura Road, Sarita Vihar, New Delhi", "emergency_contact": "+91-11-26925858"},
        ]
        for h_data in sample_hospitals:
            hosp = db.query(Hospital).filter_by(name=h_data["name"]).first()
            if not hosp:
                hosp = Hospital(**h_data)
                db.add(hosp)
                counts["hospitals"] += 1
            else:
                for k, v in h_data.items():
                    setattr(hosp, k, v)
        db.commit()

        # 3. RESCUE TEAMS (Idempotent by team_name)
        sample_teams = [
            {"team_name": "NDRF Quick Response Team Alpha", "vehicle_type": "RESCUE_VAN", "status": "AVAILABLE", "latitude": 28.6139, "longitude": 77.2090, "members": 12},
            {"team_name": "Delhi Fire Service Station 4", "vehicle_type": "FIRE_TRUCK", "status": "AVAILABLE", "latitude": 28.6289, "longitude": 77.2065, "members": 8},
            {"team_name": "CATS Emergency Ambulance Team 1", "vehicle_type": "AMBULANCE", "status": "AVAILABLE", "latitude": 28.5921, "longitude": 77.2270, "members": 4},
            {"team_name": "Disaster Flood Boat Patrol 2", "vehicle_type": "BOAT", "status": "AVAILABLE", "latitude": 28.6415, "longitude": 77.2510, "members": 6},
        ]
        for t_data in sample_teams:
            team = db.query(RescueTeam).filter_by(team_name=t_data["team_name"]).first()
            if not team:
                team = RescueTeam(**t_data)
                db.add(team)
                counts["teams"] += 1
            else:
                for k, v in t_data.items():
                    setattr(team, k, v)
        db.commit()

        # 4. SHELTERS (Idempotent by name)
        sample_shelters = [
            {"name": "Thyagaraj Stadium Evacuation Hub", "latitude": 28.5796, "longitude": 77.2183, "capacity": 1500, "current_occupancy": 320, "address": "INA Colony, New Delhi"},
            {"name": "Indira Gandhi Indoor Stadium Shelter", "latitude": 28.6293, "longitude": 77.2488, "capacity": 2500, "current_occupancy": 480, "address": "IP Estate, New Delhi"},
            {"name": "Talkatora Stadium Relief Camp", "latitude": 28.6231, "longitude": 77.1942, "capacity": 1000, "current_occupancy": 150, "address": "President's Estate, New Delhi"},
        ]
        for s_data in sample_shelters:
            shelter = db.query(Shelter).filter_by(name=s_data["name"]).first()
            if not shelter:
                shelter = Shelter(**s_data)
                db.add(shelter)
                counts["shelters"] += 1
            else:
                for k, v in s_data.items():
                    setattr(shelter, k, v)
        db.commit()

        # 5. INCIDENTS (Idempotent by title)
        sample_incidents = [
            {
                "title": "Sector 17 Commercial Center Structural Fire",
                "disaster_type": "FIRE",
                "severity": "CRITICAL",
                "status": "ACTIVE",
                "latitude": 30.7399,
                "longitude": 76.7830,
                "affected_radius_meters": 800.0,
                "estimated_casualties": 12,
                "critical_patients": 3,
                "priority": "CRITICAL",
                "reported_by": reporter_id,
            },
            {
                "title": "Industrial Chemical Leakage - Mayapuri",
                "disaster_type": "HAZMAT",
                "severity": "CRITICAL",
                "status": "ACTIVE",
                "latitude": 28.6310,
                "longitude": 77.1260,
                "affected_radius_meters": 1200.0,
                "estimated_casualties": 14,
                "critical_patients": 4,
                "priority": "CRITICAL",
                "reported_by": reporter_id,
            },
            {
                "title": "Yamuna River Low-Lying Inundation",
                "disaster_type": "FLOOD",
                "severity": "HIGH",
                "status": "ACTIVE",
                "latitude": 28.6500,
                "longitude": 77.2450,
                "affected_radius_meters": 2000.0,
                "estimated_casualties": 6,
                "critical_patients": 1,
                "priority": "HIGH",
                "reported_by": reporter_id,
            },
            {
                "title": "Commercial Complex Structural Collapse",
                "disaster_type": "EARTHQUAKE",
                "severity": "HIGH",
                "status": "ACTIVE",
                "latitude": 28.6280,
                "longitude": 77.2150,
                "affected_radius_meters": 600.0,
                "estimated_casualties": 8,
                "critical_patients": 2,
                "priority": "HIGH",
                "reported_by": reporter_id,
            },
        ]
        for inc_data in sample_incidents:
            inc = db.query(Incident).filter_by(title=inc_data["title"]).first()
            if not inc:
                inc = Incident(**inc_data)
                db.add(inc)
                counts["incidents"] += 1
            else:
                for k, v in inc_data.items():
                    setattr(inc, k, v)
        db.commit()

        # 6. EARLY WARNING ALERTS (Idempotent by title)
        sample_alerts = [
            {
                "title": "Flash Flood Advisory: Yamuna Basin Catchment",
                "message": "Evacuate low-lying riverbanks immediately. Report to designated community shelters.",
                "severity": "CRITICAL",
                "target_role": "ALL",
                "is_read": False,
            },
            {
                "title": "High Wind & Severe Thunderstorm Warning",
                "message": "Secure rooftop loose items. Commercial vehicles advised to reduce highway speed.",
                "severity": "WARNING",
                "target_role": "ALL",
                "is_read": False,
            },
        ]
        for a_data in sample_alerts:
            alt = db.query(Alert).filter_by(title=a_data["title"]).first()
            if not alt:
                alt = Alert(**a_data)
                db.add(alt)
                counts["alerts"] += 1
            else:
                for k, v in a_data.items():
                    setattr(alt, k, v)
        db.commit()

        print(f"[✓] Seeding completed: {counts}")
        return counts

    except Exception as exc:
        db.rollback()
        print(f"[!] Seeding failed: {exc}")
        raise exc
    finally:
        if close_on_finish:
            db.close()


if __name__ == "__main__":
    seed_demo_data()
