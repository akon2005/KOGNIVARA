import os
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

os.environ["KOGNIVARA_OFFLINE_EMBEDDINGS"] = "1"

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.models import (
    Department,
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    UserDepartmentMembership,
)
from app.security.auth import hash_password


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_kognivara.db"
    upload_dir = tmp_path / "uploads"
    reports_dir = tmp_path / "reports"
    upload_dir.mkdir()
    reports_dir.mkdir()

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(upload_dir))
    monkeypatch.setenv("REPORTS_STORAGE_PATH", str(reports_dir))
    monkeypatch.setenv("LLM_PROVIDER", "local_extractive")
    monkeypatch.setenv("OCR_ENABLED", "false")
    get_settings.cache_clear()

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Seed base org, roles, 2 departments (IT, FIN), and 3 users
    with TestingSessionLocal() as db:
        org = Organization(name="Test Org", slug="test-org", is_active=True)
        db.add(org)
        db.flush()

        p_read = Permission(code="documents:read", resource="documents", action="read")
        db.add(p_read)
        db.flush()

        r_super = Role(name="super_admin", display_name="Super Admin")
        r_dept = Role(name="department_admin", display_name="Department Admin")
        r_emp = Role(name="employee", display_name="Employee")
        db.add_all([r_super, r_dept, r_emp])
        db.flush()
        db.add_all([
            RolePermission(role_id=r_super.id, permission_id=p_read.id),
            RolePermission(role_id=r_dept.id, permission_id=p_read.id),
            RolePermission(role_id=r_emp.id, permission_id=p_read.id),
        ])

        dept_it = Department(organization_id=org.id, name="Information Technology", code="IT", is_active=True)
        dept_fin = Department(organization_id=org.id, name="Finance", code="FIN", is_active=True)
        db.add_all([dept_it, dept_fin])
        db.flush()

        pw = hash_password("TestPass@123")
        u_admin = User(organization_id=org.id, role_id=r_super.id, email="admin@test.org", full_name="Admin User", hashed_password=pw)
        u_it = User(organization_id=org.id, role_id=r_emp.id, email="it@test.org", full_name="IT Employee", hashed_password=pw)
        u_fin = User(organization_id=org.id, role_id=r_emp.id, email="fin@test.org", full_name="Finance Employee", hashed_password=pw)
        u_it_admin = User(organization_id=org.id, role_id=r_dept.id, email="itadmin@test.org", full_name="IT Admin", hashed_password=pw)
        db.add_all([u_admin, u_it, u_fin, u_it_admin])
        db.flush()

        db.add_all([
            UserDepartmentMembership(user_id=u_it.id, department_id=dept_it.id, is_primary=True),
            UserDepartmentMembership(user_id=u_fin.id, department_id=dept_fin.id, is_primary=True),
            UserDepartmentMembership(user_id=u_it_admin.id, department_id=dept_it.id, is_department_admin=True, is_primary=True),
        ])
        db.commit()

        seed_info = {
            "org_id": org.id,
            "dept_it_id": dept_it.id,
            "dept_fin_id": dept_fin.id,
        }

    with TestClient(app) as client:
        yield client, seed_info

    app.dependency_overrides.clear()
    get_settings.cache_clear()
