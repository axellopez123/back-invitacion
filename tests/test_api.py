import io
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest_asyncio.fixture
async def client(tmp_path, monkeypatch):
    from app.services.settings_service import settings_service
    monkeypatch.setattr(settings_service, "media_dir", tmp_path / "media")

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test_wedding_api.db")

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_full_wedding_rsvp_and_admin_workflow(client: AsyncClient):
    # 1. Health check
    health_res = await client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    # 2. Bootstrap initial admin
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "novios@boda.com",
            "password": "Password123!",
            "full_name": "Alejandra & Axel",
        },
    )
    assert reg_res.status_code == 201
    assert reg_res.json()["role"] == "admin"

    # Second public register must be blocked
    blocked_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "intruso@boda.com",
            "password": "Password123!",
            "full_name": "Intruso",
        },
    )
    assert blocked_reg.status_code == 403

    # 3. Login & verify /auth/me
    login_res = await client.post(
        "/api/v1/auth/login",
        data={"username": "novios@boda.com", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Alejandra & Axel"

    # 4. Admin creates a family with string members (auto slug from accented name)
    fam_res = await client.post(
        "/api/v1/families",
        headers=headers,
        json={
            "family_name": "Familia Pérez",
            "assigned_tickets": 4,
            "side": "novia",
            "table_number": "Mesa 1",
            "personal_message": "¡Los esperamos con mucho cariño!",
            "contact_phone": "5213312345678",
            "invitation_sent": True,
            "internal_notes": "Tíos maternos",
            "members": [
                "Sr. Carlos Pérez",
                "Sra. María Elena de Pérez",
                {"full_name": "Sofía Pérez", "is_child": False},
                {"full_name": "Diego Pérez", "is_child": True},
            ],
        },
    )
    assert fam_res.status_code == 201
    fam_perez = fam_res.json()
    assert fam_perez["slug"] == "familia-perez"
    assert fam_perez["invitation_path"] == "/invitado/familia-perez"
    assert len(fam_perez["members"]) == 4
    assert fam_perez["rsvp_status"] == "pending"
    perez_id = fam_perez["id"]

    # 5. Bulk create additional families
    bulk_res = await client.post(
        "/api/v1/families/bulk",
        headers=headers,
        json={
            "families": [
                {
                    "family_name": "Familia García",
                    "assigned_tickets": 3,
                    "side": "novio",
                    "members": ["Sr. Miguel García", "Sra. Carmen López", "Valeria García"],
                },
                {
                    "family_name": "Familia Ramírez",
                    "assigned_tickets": 2,
                    "side": "amigos",
                    "members": ["Luis Ramírez", "Fernanda Torres"],
                },
            ]
        },
    )
    assert bulk_res.status_code == 201
    assert len(bulk_res.json()) == 2

    # 6. Admin searches families by an individual member name
    search_res = await client.get("/api/v1/families", headers=headers, params={"search": "Valeria"})
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["slug"] == "familia-garcia"

    # 7. Public directory hides internal admin notes and phone
    pub_list = await client.get("/api/v1/invitations")
    assert pub_list.status_code == 200
    assert len(pub_list.json()) == 3
    assert "internal_notes" not in pub_list.json()[0]
    assert "contact_phone" not in pub_list.json()[0]

    # 8. Guest opens their unique invitation link (/invitations/familia-perez)
    pub_perez = await client.get("/api/v1/invitations/familia-perez")
    assert pub_perez.status_code == 200
    pub_data = pub_perez.json()
    assert pub_data["assigned_tickets"] == 4
    assert pub_data["max_selectable_tickets"] == 4
    assert "internal_notes" not in pub_data

    # Confirm invitation_opened_at was recorded
    admin_perez_after_open = await client.get(f"/api/v1/families/{perez_id}", headers=headers)
    assert admin_perez_after_open.json()["invitation_opened_at"] is not None

    # 9. Guest tries to confirm MORE people than assigned -> 422
    too_many_res = await client.post(
        "/api/v1/invitations/familia-perez/rsvp",
        json={"confirmed_tickets": 5},
    )
    assert too_many_res.status_code == 422

    # 10. Guest confirms partial attendance by count (2 of 4 people)
    partial_res = await client.post(
        "/api/v1/invitations/familia-perez/rsvp",
        json={
            "confirmed_tickets": 2,
            "rsvp_note": "Solo podremos ir 2 personas, ¡muchas felicidades!",
        },
    )
    assert partial_res.status_code == 200
    assert partial_res.json()["confirmed_tickets"] == 2
    assert partial_res.json()["rsvp_status"] == "partial"
    assert partial_res.json()["rsvp_responded_at"] is not None

    # Admin cannot shrink assigned_tickets below confirmed_tickets (2)
    shrink_res = await client.patch(
        f"/api/v1/families/{perez_id}",
        headers=headers,
        json={"assigned_tickets": 1},
    )
    assert shrink_res.status_code == 422

    # 11. Guest updates RSVP selecting specific members + dietary restrictions (all 4 attending)
    member_selections = [
        {
            "member_id": m["id"],
            "is_attending": True,
            "dietary_restrictions": "Vegetariana" if m["full_name"] == "Sofía Pérez" else None,
        }
        for m in fam_perez["members"]
    ]
    full_confirm_res = await client.put(
        "/api/v1/invitations/familia-perez/rsvp",
        json={
            "member_selections": member_selections,
            "rsvp_note": "¡Al final sí vamos los 4!",
        },
    )
    assert full_confirm_res.status_code == 200
    assert full_confirm_res.json()["confirmed_tickets"] == 4
    assert full_confirm_res.json()["rsvp_status"] == "confirmed"
    sofia = next(m for m in full_confirm_res.json()["members"] if m["full_name"] == "Sofía Pérez")
    assert sofia["dietary_restrictions"] == "Vegetariana"
    assert sofia["is_attending"] is True

    # 12. Second family declines (0 attending)
    decline_res = await client.post(
        "/api/v1/invitations/familia-garcia/rsvp",
        json={
            "confirmed_tickets": 0,
            "rsvp_note": "Estaremos fuera de la ciudad, un abrazo enorme.",
        },
    )
    assert decline_res.status_code == 200
    assert decline_res.json()["confirmed_tickets"] == 0
    assert decline_res.json()["rsvp_status"] == "declined"
    assert all(m["is_attending"] is False for m in decline_res.json()["members"])

    # 13. Check Dashboard summary
    dash_res = await client.get("/api/v1/dashboard", headers=headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["total_families"] == 3
    assert dash["families_confirmed"] == 1
    assert dash["families_declined"] == 1
    assert dash["families_pending"] == 1
    assert dash["total_assigned_tickets"] == 9  # 4 + 3 + 2
    assert dash["total_confirmed_tickets"] == 4
    assert dash["total_declined_tickets"] == 3
    assert dash["total_pending_tickets"] == 2
    assert dash["confirmed_children_count"] == 1  # Diego Pérez
    assert len(dash["recent_rsvps"]) == 2

    # 14. Admin manages an individual member under Familia Pérez
    add_member_res = await client.post(
        f"/api/v1/families/{perez_id}/members",
        headers=headers,
        json={"full_name": "Abuela Rosa", "is_child": False},
    )
    assert add_member_res.status_code == 201
    new_member_id = add_member_res.json()["id"]

    upd_member_res = await client.patch(
        f"/api/v1/families/{perez_id}/members/{new_member_id}",
        headers=headers,
        json={"dietary_restrictions": "Sin gluten"},
    )
    assert upd_member_res.status_code == 200
    assert upd_member_res.json()["dietary_restrictions"] == "Sin gluten"

    del_member_res = await client.delete(
        f"/api/v1/families/{perez_id}/members/{new_member_id}",
        headers=headers,
    )
    assert del_member_res.status_code == 204

    # 15. Admin resets Familia Pérez back to pending via admin RSVP endpoint
    reset_res = await client.patch(
        f"/api/v1/families/{perez_id}/rsvp",
        headers=headers,
        json={"reset_to_pending": True},
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["rsvp_status"] == "pending"
    assert reset_res.json()["confirmed_tickets"] == 0

    # 16. Collaborative playlist songs (public suggest + list + admin delete)
    song_res = await client.post(
        "/api/v1/songs",
        json={
            "title": "Suavemente",
            "artist": "Elvis Crespo",
            "suggested_by": "Familia Pérez",
            "family_slug": "familia-perez",
        },
    )
    assert song_res.status_code == 201
    song_data = song_res.json()
    assert song_data["family_id"] == perez_id

    songs_list = await client.get("/api/v1/songs")
    assert songs_list.status_code == 200
    assert len(songs_list.json()) == 1

    del_song = await client.delete(f"/api/v1/songs/{song_data['id']}", headers=headers)
    assert del_song.status_code == 204

    # 17. Wedding Settings & Custom Background Music Management
    get_cfg = await client.get("/api/v1/settings")
    assert get_cfg.status_code == 200
    assert get_cfg.json()["config"]["couple"]["bride"] == "Alejandra"
    assert get_cfg.json()["config"]["rsvp"]["deadline"] == "3 de Enero de 2027"

    # Unauthenticated patch must fail
    unauth_patch = await client.patch("/api/v1/settings", json={"config": {"hero": {"quote": "Hack"}}})
    assert unauth_patch.status_code == 401

    # Admin updates invitation content
    patch_cfg = await client.patch(
        "/api/v1/settings",
        headers=headers,
        json={
            "config": {
                "hero": {"quote": "Una nueva historia comienza hoy."},
                "adultsOnly": {"title": "Evento Exclusivo para Adultos"},
            }
        },
    )
    assert patch_cfg.status_code == 200
    assert patch_cfg.json()["config"]["hero"]["quote"] == "Una nueva historia comienza hoy."
    assert patch_cfg.json()["config"]["couple"]["bride"] == "Alejandra"

    # Admin uploads custom background MP3 song
    fake_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00fake-mp3-audio-payload"
    upload_res = await client.post(
        "/api/v1/settings/music/upload",
        headers=headers,
        files={"file": ("vals.mp3", io.BytesIO(fake_mp3), "audio/mpeg")},
        data={"title": "Perfect", "artist": "Ed Sheeran"},
    )
    assert upload_res.status_code == 200
    music_cfg = upload_res.json()["config"]["music"]
    assert music_cfg["title"] == "Perfect"
    assert music_cfg["artist"] == "Ed Sheeran"
    assert music_cfg["isCustomUploaded"] is True
    assert "/settings/music/file/" in music_cfg["src"]

    # Stream uploaded audio file publicly
    stream_res = await client.get(music_cfg["src"])
    assert stream_res.status_code == 200
    assert stream_res.content == fake_mp3

    # Admin removes custom uploaded song
    del_music = await client.delete("/api/v1/settings/music", headers=headers)
    assert del_music.status_code == 200
    assert del_music.json()["config"]["music"]["isCustomUploaded"] is False

    # Admin uploads custom image (for cover/venue/gallery) and fetches it publicly
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png"
    img_up = await client.post(
        "/api/v1/settings/image/upload",
        headers=headers,
        files={"file": ("pareja.png", io.BytesIO(fake_png), "image/png")},
    )
    assert img_up.status_code == 200
    img_url = img_up.json()["url"]
    img_get = await client.get(img_url)
    assert img_get.status_code == 200
    assert img_get.content == fake_png

    # Admin manually closes online RSVP -> public RSVP rejected with 422
    close_rsvp = await client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"config": {"rsvp": {"allowOnlineRsvp": False}}},
    )
    assert close_rsvp.status_code == 200
    blocked_rsvp = await client.post(
        "/api/v1/invitations/familia-perez/rsvp",
        json={"confirmed_tickets": 2},
    )
    assert blocked_rsvp.status_code == 422

