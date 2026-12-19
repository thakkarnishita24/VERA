"""Vendor creation, retrieval, updates, deletion and persistence across connections."""
import pytest

from database.repository import Repository


def test_create_and_retrieve_vendor(repo):
    v = repo.create_vendor(name="Test Vendor", criticality="High", industry="SaaS", service_description="Test service")
    fetched = repo.get_vendor(v.id)
    assert fetched.name == "Test Vendor"
    assert fetched.criticality == "High"


def test_duplicate_vendor_name_rejected(repo):
    repo.create_vendor(name="Dup")
    with pytest.raises(ValueError):
        repo.create_vendor(name="Dup")


def test_invalid_criticality_rejected(repo):
    with pytest.raises(ValueError):
        repo.create_vendor(name="Bad", criticality="Severe")


def test_empty_name_rejected(repo):
    with pytest.raises(ValueError):
        repo.create_vendor(name="   ")


def test_update_and_delete_vendor(repo):
    v = repo.create_vendor(name="Editable", criticality="Low")
    repo.update_vendor(v.id, criticality="Critical")
    assert repo.get_vendor(v.id).criticality == "Critical"
    repo.delete_vendor(v.id)
    assert repo.get_vendor(v.id) is None


def test_persistence_across_connections(settings):
    r1 = Repository(settings.db_path)
    v = r1.create_vendor(name="Persisted")
    r1.engine.dispose()
    r2 = Repository(settings.db_path)
    assert any(x.name == "Persisted" for x in r2.list_vendors())
    assert r2.get_vendor(v.id) is not None


def test_audit_log_records_actions(repo):
    repo.create_vendor(name="Audited")
    actions = [a.action for a in repo.list_audit()]
    assert "vendor_created" in actions
