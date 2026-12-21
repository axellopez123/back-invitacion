import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.exceptions import BusinessRuleViolationException, DuplicateEntityException
from app.db.base import Base
from app.models.enums import FamilySide, RsvpStatus
from app.schemas.family import FamilyCreate, RsvpConfirmRequest
from app.services.family_service import family_service
from app.utils.slug import slugify


@pytest_asyncio.fixture
async def db_session(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test_services.db")

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


def test_slugify_normalizes_accents_and_symbols():
    assert slugify("Familia Pérez & López") == "familia-perez-lopez"
    assert slugify("  Sra. María Núñez  ") == "sra-maria-nunez"
    assert slugify("!!!") == "familia"


@pytest.mark.asyncio
async def test_auto_unique_slug_and_duplicate_explicit_slug(db_session: AsyncSession):
    f1 = await family_service.create_family(
        db_session,
        FamilyCreate(family_name="Familia López", assigned_tickets=3, side=FamilySide.GROOM),
    )
    f2 = await family_service.create_family(
        db_session,
        FamilyCreate(family_name="Familia López", assigned_tickets=2, side=FamilySide.BRIDE),
    )
    assert f1.slug == "familia-lopez"
    assert f2.slug == "familia-lopez-2"

    with pytest.raises(DuplicateEntityException):
        await family_service.create_family(
            db_session,
            FamilyCreate(
                family_name="Otra Familia",
                slug="familia-lopez",
                assigned_tickets=2,
            ),
        )


@pytest.mark.asyncio
async def test_rsvp_rejects_foreign_members_and_mismatched_counts(db_session: AsyncSession):
    fam_a = await family_service.create_family(
        db_session,
        FamilyCreate(
            family_name="Familia A",
            assigned_tickets=3,
            members=["Persona A1", "Persona A2", "Persona A3"],
        ),
    )
    fam_b = await family_service.create_family(
        db_session,
        FamilyCreate(
            family_name="Familia B",
            assigned_tickets=2,
            members=["Persona B1", "Persona B2"],
        ),
    )

    # Reject member ID from another family
    with pytest.raises(BusinessRuleViolationException):
        await family_service.confirm_rsvp_by_slug(
            db_session,
            fam_a.slug,
            RsvpConfirmRequest(attending_member_ids=[fam_b.members[0].id]),
        )

    # Reject confirmed_tickets smaller than selected attending members
    with pytest.raises(BusinessRuleViolationException):
        await family_service.confirm_rsvp_by_slug(
            db_session,
            fam_a.slug,
            RsvpConfirmRequest(
                confirmed_tickets=1,
                attending_member_ids=[fam_a.members[0].id, fam_a.members[1].id],
            ),
        )

    # Valid selection by attending_member_ids derives confirmed_tickets automatically
    updated = await family_service.confirm_rsvp_by_slug(
        db_session,
        fam_a.slug,
        RsvpConfirmRequest(
            attending_member_ids=[fam_a.members[0].id, fam_a.members[1].id],
            rsvp_note="Vamos 2 de 3",
        ),
    )
    assert updated.confirmed_tickets == 2
    assert updated.rsvp_status == RsvpStatus.PARTIAL
    attending_names = [m.full_name for m in updated.members if m.is_attending]
    assert attending_names == ["Persona A1", "Persona A2"]


@pytest.mark.asyncio
async def test_public_rsvp_blocked_after_deadline(db_session: AsyncSession, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.core.config import settings

    fam = await family_service.create_family(
        db_session,
        FamilyCreate(family_name="Familia Tarde", assigned_tickets=2),
    )
    past_deadline = datetime.now(timezone.utc) - timedelta(days=1)
    monkeypatch.setattr(settings, "RSVP_DEADLINE", past_deadline)

    with pytest.raises(BusinessRuleViolationException):
        await family_service.confirm_rsvp_by_slug(
            db_session,
            fam.slug,
            RsvpConfirmRequest(confirmed_tickets=2),
        )

