"""
Script de carga inicial (seed) idempotente para la invitación de boda.

Crea:
1. El usuario administrador inicial (configurado vía .env o valores por defecto).
2. Las familias iniciales definidas en el frontend (`invitacion-boda/src/data/guests.ts`).

Uso:
    python -m scripts.seed
"""

import asyncio
import os
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.models.enums import FamilySide, UserRole
from app.models.family import Family
from app.models.user import User
from app.schemas.family import FamilyCreate
from app.services.family_service import family_service
from app.services.settings_service import settings_service


INITIAL_FAMILIES = [
    {
        "slug": "familia-perez",
        "family_name": "Familia Pérez",
        "assigned_tickets": 4,
        "side": FamilySide.BOTH,
        "members": [
            "Sr. Carlos Pérez",
            "Sra. María Elena de Pérez",
            "Sofía Pérez",
            "Diego Pérez",
        ],
        "personal_message": (
            "Gracias por acompañarnos en cada capítulo de nuestra vida. "
            "Será un honor compartir esta noche tan especial con ustedes."
        ),
    },
    {
        "slug": "familia-garcia",
        "family_name": "Familia García",
        "assigned_tickets": 3,
        "side": FamilySide.BOTH,
        "members": [
            "Sr. Miguel García",
            "Sra. Carmen López",
            "Valeria García",
        ],
        "personal_message": (
            "Su cariño ha sido parte fundamental de nuestra historia. "
            "¡Los esperamos para brindar juntos!"
        ),
    },
    {
        "slug": "familia-lopez",
        "family_name": "Familia López",
        "assigned_tickets": 5,
        "side": FamilySide.GROOM,
        "members": [
            "Sr. Eduardo López",
            "Sra. Gabriela Morales",
            "Mateo López",
            "Camila López",
            "Lucía López",
        ],
        "personal_message": (
            "Nada nos hace más felices que celebrar nuestro amor rodeados "
            "de personas tan queridas como ustedes."
        ),
    },
    {
        "slug": "familia-hernandez",
        "family_name": "Familia Hernández",
        "assigned_tickets": 2,
        "side": FamilySide.BRIDE,
        "members": [
            "Sr. Javier Hernández",
            "Sra. Andrea Silva",
        ],
        "personal_message": (
            "Queremos que sean testigos de nuestro gran sí y bailar juntos hasta el amanecer."
        ),
    },
    {
        "slug": "familia-martinez",
        "family_name": "Familia Martínez",
        "assigned_tickets": 4,
        "side": FamilySide.GROOM,
        "members": [
            "Sr. Alejandro Martínez",
            "Sra. Rosa María Vega",
            "Sebastián Martínez",
            "Mariana Martínez",
        ],
        "personal_message": (
            "Su presencia iluminará aún más el día más importante de nuestras vidas."
        ),
    },
    {
        "slug": "familia-rodriguez",
        "family_name": "Familia Rodríguez",
        "assigned_tickets": 3,
        "side": FamilySide.BOTH,
        "members": [
            "Sr. Daniel Rodríguez",
            "Sra. Paola Castro",
            "Emiliano Rodríguez",
        ],
        "personal_message": (
            "Hemos preparado cada detalle pensando en compartir momentos inolvidables con ustedes."
        ),
    },
    {
        "slug": "familia-ramirez",
        "family_name": "Familia Ramírez",
        "assigned_tickets": 2,
        "side": FamilySide.FRIENDS,
        "members": [
            "Luis Ramírez",
            "Fernanda Torres",
        ],
        "personal_message": (
            "¡Prepárense para celebrar, brindar y crear recuerdos eternos con nosotros!"
        ),
    },
    {
        "slug": "familia-sanchez",
        "family_name": "Familia Sánchez",
        "assigned_tickets": 4,
        "side": FamilySide.BOTH,
        "members": [
            "Sr. Arturo Sánchez",
            "Sra. Claudia Mendoza",
            "Regina Sánchez",
            "Santiago Sánchez",
        ],
        "personal_message": (
            "Con todo nuestro amor, hemos reservado sus boletos especiales para celebrar junto a ustedes."
        ),
    },
]


async def seed() -> None:
    # Ensure tables exist when running quickly with SQLite in dev
    if settings.DATABASE_URL.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        # 1. Seed default admin ONLY if there are no users yet in the database
        total_users = (await session.execute(select(func.count(User.id)))).scalar_one()
        if total_users == 0:
            admin_email = settings.ADMIN_EMAIL.lower().strip()
            admin = User(
                email=admin_email,
                hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                full_name=settings.ADMIN_FULL_NAME,
                role=UserRole.ADMIN,
                is_active=True,
            )
            session.add(admin)
            print(f"[seed] Administrador inicial creado: {admin_email}")
        else:
            print(f"[seed] Ya existen {total_users} administrador(es); omitiendo admin inicial.")

        # 2. Seed initial sample families ONLY when explicitly enabled (SEED_SAMPLE_FAMILIES=true) and table is empty
        seed_samples = os.getenv("SEED_SAMPLE_FAMILIES", "false").lower() in ("1", "true", "yes")
        total_families = (await session.execute(select(func.count(Family.id)))).scalar_one()
        created_count = 0
        if seed_samples and total_families == 0:
            for item in INITIAL_FAMILIES:
                await family_service.create_family(session, FamilyCreate(**item))
                created_count += 1
            print(f"[seed] Familias de ejemplo creadas: {created_count}")
        else:
            print(f"[seed] Familias reales en BD: {total_families} (sin carga de ejemplos).")

        await settings_service.get_or_create_settings(session)
        await session.commit()
        print("[seed] Configuración de invitación verificada.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
