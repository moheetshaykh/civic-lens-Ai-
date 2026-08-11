"""
seed_data.py — Populate the database with initial demo data.

Run this script directly to create database tables and seed baseline data:
    python seed_data.py
"""
import logging
import random
from datetime import datetime, timedelta, timezone

from app.services.auth_service import hash_password


from app.database import DatabaseManager, engine
from app.models import Base, Citizen, Complaint, Department, AdminUser, StatusEnum, PriorityEnum, CategoryEnum

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEPARTMENTS = [
    {"name": "Water & Power Department", "specialization": "Water/Drainage"},
    {"name": "Sanitation & Environment Department", "specialization": "Waste Management"},
    {"name": "Public Works Department", "specialization": "Roads & Infrastructure"},
    {"name": "Electrical Grid & Utilities Department", "specialization": "Electricity"},
    {"name": "Municipal Safety & Police Liaison", "specialization": "Public Safety"},
    {"name": "General Municipal Services", "specialization": None},
]

CITIZENS = [
    {"name": "Jane Doe", "email": "jane@example.com", "password": "password123"},
    {"name": "John Smith", "email": "john@example.com", "password": "password123"},
    {"name": "Alice Johnson", "email": "alice@example.com", "password": "password123"},
]

COMPLAINTS = [
    {
        "title": "Massive Water Leak on Main St.",
        "description": "Water is erupting from the sidewalk right in front of the bakery.",
        "location": "Main St & 1st Ave",
        "category": CategoryEnum.water_drainage,
        "priority": PriorityEnum.critical,
        "status": StatusEnum.in_progress,
        "ai_summary": "Major burst pipe flooding sidewalk. Intervention needed immediately.",
        "vision_label": "Water Leak / Flooding",
        "vision_conf": 0.95,
        "days_ago": 1,
        "res_hours": None,
    },
    {
        "title": "Severe Pothole on Highway 5",
        "description": "Deep crater in the right lane causing tire blowouts.",
        "location": "Highway 5, Mile marker 12",
        "category": CategoryEnum.roads_infrastructure,
        "priority": PriorityEnum.high,
        "status": StatusEnum.open,
        "ai_summary": "Dangerous pothole damaging vehicles on Highway 5.",
        "vision_label": "Pothole / Road Damage",
        "vision_conf": 0.88,
        "days_ago": 2,
        "res_hours": None,
    },
    {
        "title": "Garbage Overflow at Park",
        "description": "Bins are overflowing and causing a terrible smell in the municipal park.",
        "location": "Central Park Playground",
        "category": CategoryEnum.waste_management,
        "priority": PriorityEnum.medium,
        "status": StatusEnum.resolved,
        "ai_summary": "Overflowing waste bins at public park emitting odor.",
        "vision_label": "Garbage Overflow",
        "vision_conf": 0.92,
        "days_ago": 5,
        "res_hours": 36.5,
    },
    {
        "title": "Streetlight Out",
        "description": "The streetlight outside my house has been out for weeks.",
        "location": "123 Maple St",
        "category": CategoryEnum.electricity,
        "priority": PriorityEnum.low,
        "status": StatusEnum.resolved,
        "ai_summary": "Single broken streetlight on residential block.",
        "vision_label": "Broken Infrastructure",
        "vision_conf": 0.65,
        "days_ago": 14,
        "res_hours": 120.0,  # Outlier
    },
    {
        "title": "Water Main Break",
        "description": "Water is shooting up 10 feet in the air!",
        "location": "Broadway & 4th",
        "category": CategoryEnum.water_drainage,
        "priority": PriorityEnum.critical,
        "status": StatusEnum.assigned,
        "ai_summary": "High-pressure water main break creating a geyser.",
        "vision_label": "Water Leak / Flooding",
        "vision_conf": 0.98,
        "days_ago": 0,
        "res_hours": None,
    },
    {
        "title": "Water Main Burst (Duplicate)",
        "description": "There is a massive geyser of water at Broadway and 4th!",
        "location": "Broadway & 4th",
        "category": CategoryEnum.water_drainage,
        "priority": PriorityEnum.critical,
        "status": StatusEnum.resolved,
        "ai_summary": "High-pressure water main break.",
        "vision_label": "Water Leak / Flooding",
        "vision_conf": 0.97,
        "days_ago": 0,
        "res_hours": 0.5,
        "is_duplicate": True,
    }
]

def seed_db():
    logger.info("Initializing database schema...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with DatabaseManager.get_session() as session:
        # Seed Departments
        depts = []
        for d in DEPARTMENTS:
            dept = Department(name=d["name"], contact_email=f"admin_{d['name'].split()[0].lower()}@civiclens.gov", specialization=d["specialization"])
            session.add(dept)
            depts.append(dept)
        session.flush()

        # Seed Admin (with properly hashed password)
        admin = AdminUser(
            username="admin",
            email="admin@civiclens.gov",
            role="admin",
            hashed_password=hash_password("admin123"),
            is_active=True,
        )
        session.add(admin)

        # Seed Citizens (with properly hashed passwords)
        cits = []
        for c in CITIZENS:
            cit = Citizen(
                name=c["name"],
                email=c["email"],
                hashed_password=hash_password(c["password"]),
                is_active=True,
            )
            session.add(cit)
            cits.append(cit)
        session.flush()

        # Seed Complaints
        now = datetime.now(timezone.utc)
        duplicate_parent_id = None

        for i, c_data in enumerate(COMPLAINTS):
            created = now - timedelta(days=c_data["days_ago"], hours=random.randint(1, 10))
            resolved = None
            if c_data["status"] == StatusEnum.resolved and c_data.get("res_hours"):
                resolved = created + timedelta(hours=c_data["res_hours"])

            # Map department
            dept_id = next((d.id for d in depts if d.specialization == c_data["category"].value), None)
            cit = random.choice(cits)

            is_duplicate = c_data.get("is_duplicate", False)

            comp = Complaint(
                ticket_number=f"CIV-{8001+i}",
                title=c_data["title"],
                description=c_data["description"],
                location_text=c_data["location"],
                category=c_data["category"].value,
                priority=c_data["priority"].value,
                status=c_data["status"].value,
                ai_summary=c_data["ai_summary"],
                ai_category_confidence=random.uniform(0.85, 0.99),
                ai_priority_confidence=random.uniform(0.75, 0.99),
                vision_label=c_data.get("vision_label"),
                vision_confidence=c_data.get("vision_conf"),
                created_at=created,
                updated_at=created,
                resolved_at=resolved,
                resolution_time_hours=c_data.get("res_hours"),
                citizen_id=cit.id,
                department_id=dept_id,
            )

            if is_duplicate and duplicate_parent_id:
                comp.is_duplicate_flag = True
                comp.duplicate_of_id = duplicate_parent_id
                comp.duplicate_similarity_score = 0.92

            session.add(comp)
            session.flush()

            if c_data["title"] == "Water Main Break":
                duplicate_parent_id = comp.id

        logger.info("Database seeded successfully with initial data.")

if __name__ == "__main__":
    seed_db()
