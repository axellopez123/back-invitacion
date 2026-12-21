# Invitación Boda API (FastAPI)

Backend en **FastAPI + SQLAlchemy Async + Alembic** para gestionar la invitación digital de boda:

- **Administración de familias e invitados**: alta, edición, importación masiva, asignación de boletos, mesas, integrantes individuales y generación de enlaces únicos (`/invitado/<slug>`).
- **Confirmación de asistencia (RSVP) pública**: cada familia abre su enlace único y selecciona cuántas personas van a ir (de `0` hasta sus boletos asignados), opcionalmente indicando qué integrantes asistirán, restricciones alimenticias y un mensaje para los novios.
- **Dashboard en tiempo real**: conteo de familias confirmadas/parciales/declinadas/pendientes, total de boletos confirmados, desglose por lado (`novia`, `novio`, `ambos`, `amigos`) y últimas confirmaciones.
- **Playlist colaborativa**: sugerencias de canciones vinculables opcionalmente a cada familia.

## Configuración rápida (desarrollo local)

1. Copia `.env.example` a `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
   > Si quieres probar inmediatamente sin instalar PostgreSQL, cambia `USE_SQLITE_DEV=True` en `.env`.

2. Crea entorno virtual e instala dependencias:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Aplica las migraciones de Alembic:
   ```powershell
   alembic upgrade head
   ```

4. (Opcional) Carga el administrador inicial y las familias base:
   ```powershell
   python -m scripts.seed
   ```

5. Inicia el servidor:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
   Documentación interactiva (Swagger): `http://localhost:8000/api/v1/docs`

## Endpoints principales (`/api/v1`)

### Públicos (para los invitados)
- `GET /invitations` — Directorio público ligero de familias (filtrable con `?search=`).
- `GET /invitations/{slug}` — Obtiene los boletos asignados, integrantes y estado RSVP de una familia (registra primera apertura).
- `POST /invitations/{slug}/rsvp` y `PUT /invitations/{slug}/rsvp` — Confirma asistencia seleccionando cuántas personas irán (`confirmed_tickets`) y/o qué integrantes (`attending_member_ids` o `member_selections`) más nota opcional (`rsvp_note`).
- `GET /songs` / `POST /songs` — Ver y sugerir canciones para la playlist colaborativa.

### Administración (requieren JWT Bearer de `/auth/login`)
- `POST /auth/register` — Registro inicial del primer administrador (bootstrap).
- `POST /auth/login` — Inicio de sesión OAuth2 -> JWT Bearer.
- `GET /auth/me` — Perfil actual.
- `GET /families` — Listar y buscar familias (`search`, `rsvp_status`, `side`, `invitation_sent`).
- `POST /families` / `POST /families/bulk` — Crear una o varias familias con sus boletos e integrantes.
- `GET /families/{family_id}` / `PATCH /families/{family_id}` / `DELETE /families/{family_id}` — Gestión completa de cada familia.
- `PATCH /families/{family_id}/rsvp` — Confirmar, ajustar o reiniciar manualmente el RSVP desde el panel admin.
- `POST /families/{family_id}/members` / `PATCH /families/{family_id}/members/{member_id}` / `DELETE /families/{family_id}/members/{member_id}` — Gestión individual de integrantes por familia.
- `GET /dashboard` (o `/dashboard/summary`) — Estadísticas y últimas confirmaciones.
- `DELETE /songs/{song_id}` — Eliminar canción sugerida.

## Pruebas automatizadas

```powershell
pytest
```
"# back-invitacion" 
