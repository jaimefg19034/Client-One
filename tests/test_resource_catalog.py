from __future__ import annotations

import pytest

from app.resource_catalog import ResourceCatalogStore
from app.service_catalog import ServiceCatalogStore
from app.storage import ClientOneStore, NotFoundError


def setup_catalog(tmp_path):
    database = tmp_path / "resources.sqlite3"
    core = ClientOneStore(database)
    owner = core.register_owner(
        company_name="ClimaNova", slug="climanova", email="owner@example.com",
        password="a-very-secure-password",
    )
    services = ServiceCatalogStore(database)
    resources = ResourceCatalogStore(database)
    service = services.create(
        owner["organization"]["id"], name="Revisión", description=None,
        duration_minutes=60, actor_user_id=owner["user"]["id"],
    )
    return core, services, resources, owner, service


def test_resource_crud_and_audit_metadata(tmp_path):
    _, _, resources, owner, _ = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    created = resources.create(
        tenant, name="Técnico 1", kind="technician",
        description="Equipo de mantenimiento", actor_user_id=owner["user"]["id"],
    )
    assert created["active"] is True
    assert created["created_by"] == owner["user"]["id"]
    updated = resources.update(
        tenant, created["id"], actor_user_id=owner["user"]["id"],
        name="Técnico senior", active=False,
    )
    assert updated["name"] == "Técnico senior"
    assert updated["active"] is False
    assert updated["created_at"] == created["created_at"]
    assert updated["updated_at"] >= created["updated_at"]
    assert resources.list(tenant, active_only=True) == []
    assert resources.list(tenant)[0]["id"] == created["id"]


def test_resource_kind_and_input_validation(tmp_path):
    _, _, resources, owner, _ = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    with pytest.raises(ValueError):
        resources.create(tenant, name=" ", kind="technician", actor_user_id="user")
    with pytest.raises(ValueError):
        resources.create(tenant, name="X", kind="unknown", actor_user_id="user")
    with pytest.raises(ValueError):
        resources.create(tenant, name="X", kind="technician", description="x" * 1001,
                         actor_user_id="user")


def test_service_eligibility_is_tenant_scoped_and_replaces_atomically(tmp_path):
    _, _, resources, owner, service = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    first = resources.create(
        tenant, name="Técnico A", kind="technician", actor_user_id=owner["user"]["id"]
    )
    second = resources.create(
        tenant, name="Técnico B", kind="technician", actor_user_id=owner["user"]["id"]
    )
    assert resources.set_service_resources(
        tenant, service["id"], [first["id"], second["id"]],
        actor_user_id=owner["user"]["id"],
    ) == [first["id"], second["id"]]
    assert [r["id"] for r in resources.eligible_for_service(tenant, service["id"])] == [
        first["id"], second["id"]
    ]
    resources.set_service_resources(
        tenant, service["id"], [second["id"]], actor_user_id=owner["user"]["id"]
    )
    assert [r["id"] for r in resources.eligible_for_service(tenant, service["id"])] == [
        second["id"]
    ]


def test_inactive_and_foreign_resources_cannot_be_assigned(tmp_path):
    core, services, resources, owner, service = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    foreign = core.register_owner(
        company_name="Otra empresa", slug="otra-empresa", email="other@example.com",
        password="another-secure-password",
    )
    foreign_service = services.create(
        foreign["organization"]["id"], name="Servicio ajeno", description=None,
        duration_minutes=45, actor_user_id=foreign["user"]["id"],
    )
    foreign_resource = resources.create(
        foreign["organization"]["id"], name="Vehículo ajeno", kind="vehicle",
        actor_user_id=foreign["user"]["id"],
    )
    with pytest.raises(LookupError):
        resources.set_service_resources(
            tenant, service["id"], [foreign_resource["id"]],
            actor_user_id=owner["user"]["id"],
        )
    with pytest.raises(LookupError):
        resources.set_service_resources(
            tenant, foreign_service["id"], [], actor_user_id=owner["user"]["id"]
        )
    local = resources.create(
        tenant, name="Furgoneta", kind="vehicle", actor_user_id=owner["user"]["id"]
    )
    resources.update(
        tenant, local["id"], actor_user_id=owner["user"]["id"], active=False
    )
    with pytest.raises(LookupError):
        resources.set_service_resources(
            tenant, service["id"], [local["id"]], actor_user_id=owner["user"]["id"]
        )


def test_duplicate_ids_and_unknown_service_are_rejected(tmp_path):
    _, _, resources, owner, service = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    resource = resources.create(
        tenant, name="Sala 1", kind="room", actor_user_id=owner["user"]["id"]
    )
    with pytest.raises(ValueError):
        resources.set_service_resources(
            tenant, service["id"], [resource["id"], resource["id"]],
            actor_user_id=owner["user"]["id"],
        )
    with pytest.raises(LookupError):
        resources.set_service_resources(
            tenant, "missing-service", [], actor_user_id=owner["user"]["id"]
        )
    with pytest.raises(LookupError):
        resources.get(tenant, "missing-resource")



def test_service_without_explicit_resource_mapping_keeps_all_active_resources_eligible(tmp_path):
    _, _, resources, owner, service = setup_catalog(tmp_path)
    tenant = owner["organization"]["id"]
    one = resources.create(
        tenant, name="Técnico libre", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    two = resources.create(
        tenant, name="Vehículo libre", kind="vehicle",
        actor_user_id=owner["user"]["id"],
    )
    assert {item["id"] for item in resources.eligible_for_service(tenant, service["id"])} == {
        one["id"], two["id"]
    }
