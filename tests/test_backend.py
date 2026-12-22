import pytest
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from core.clock import Clock
from core.engine import earned_break_seconds, apply_multiplier, split_penalty

def test_engine_math():
    assert earned_break_seconds(3600, 60.0, 10.0) == 600
    assert apply_multiplier(100, 2.0) == 200
    d, rem = split_penalty(50, 120)
    assert d == 50
    assert rem == 70

def test_services_integration(tmp_path):
    db_file = tmp_path / "test.db"
    db = Database(str(db_file))
    migrate(db)
    
    clock = Clock()
    services = ServiceContainer(db, clock)
    
    # Ders oluşturma testi
    course = services.courses.create("Matematik", "#38bdf8")
    assert course["name"] == "Matematik"
    
    # Çalışma oturumu testi
    session = services.work.start(course["id"])
    # Gercek semada work_sessions.status kolonu yok; calisan oturum = ended_at bos.
    assert session["ended_at"] is None
    
    # Mola bakiyesi testi
    bal = services.breaks.balance(course["id"])
    assert bal == 0
