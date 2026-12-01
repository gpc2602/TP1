from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import RolUsuario, Usuario

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
USERS_FILE = DATA_DIR / "users_db.json"

DEFAULT_INITIAL_USERS = [
    {
        "nombre": "Com. César Morales",
        "email": "admin@serenazgo.gob.pe",
        "password": "Admin2026!",
        "rol": RolUsuario.administrador.value,
        "distrito": "Lima Centro",
        "activo": True,
    },
    {
        "nombre": "Sup. Patricia Vega",
        "email": "supervisor@serenazgo.gob.pe",
        "password": "Supervisor2026!",
        "rol": RolUsuario.supervisor.value,
        "distrito": "Miraflores",
        "activo": True,
    },
    {
        "nombre": "Analista Gabriela Torres",
        "email": "analista@serenazgo.gob.pe",
        "password": "Analista2026!",
        "rol": RolUsuario.analista.value,
        "distrito": "San Isidro",
        "activo": True,
    },
    {
        "nombre": "Operador Manuel Quispe",
        "email": "operador@serenazgo.gob.pe",
        "password": "Operador2026!",
        "rol": RolUsuario.operador.value,
        "distrito": "Breña",
        "activo": True,
    },
]


class UserRepository:
    """Repositorio de usuarios conectado a PostgreSQL (Neon) con respaldo local."""

    @staticmethod
    def _model_to_dict(u: Usuario, include_hash: bool = False) -> dict[str, Any]:
        rol_val = u.rol.value if isinstance(u.rol, RolUsuario) else str(u.rol)
        data: dict[str, Any] = {
            "id": u.id,
            "nombre": u.nombre,
            "email": u.email,
            "rol": rol_val,
            "distrito": getattr(u, "distrito", "Lima Centro"),
            "activo": u.activo,
            "creado_en": u.creado_en.isoformat() if u.creado_en else None,
            "ultimo_acceso": None,
        }
        if include_hash:
            data["password_hash"] = u.password_hash
        return data

    @classmethod
    async def seed_initial_users(cls, db: AsyncSession) -> None:
        """Inserta los 4 usuarios institucionales por defecto si la tabla está vacía."""
        result = await db.execute(select(Usuario.id).limit(1))
        if result.scalar_one_or_none() is not None:
            return

        for item in DEFAULT_INITIAL_USERS:
            nuevo = Usuario(
                nombre=item["nombre"],
                email=item["email"].lower(),
                password_hash=hash_password(item["password"]),
                rol=RolUsuario(item["rol"]),
                activo=item["activo"],
            )
            db.add(nuevo)
        await db.commit()

    @classmethod
    async def get_by_email(cls, email: str, db: Any = None) -> dict[str, Any] | None:
        email_clean = email.strip().lower()
        if isinstance(db, AsyncSession):
            await cls.seed_initial_users(db)
            res = await db.execute(select(Usuario).where(Usuario.email == email_clean))
            user = res.scalar_one_or_none()
            return cls._model_to_dict(user, include_hash=True) if user else None
        return None

    @classmethod
    async def get_by_id(cls, user_id: int, db: Any = None) -> dict[str, Any] | None:
        if isinstance(db, AsyncSession):
            await cls.seed_initial_users(db)
            res = await db.execute(select(Usuario).where(Usuario.id == user_id))
            user = res.scalar_one_or_none()
            return cls._model_to_dict(user, include_hash=True) if user else None
        return None

    @classmethod
    async def list_users(cls, db: Any = None) -> list[dict[str, Any]]:
        if isinstance(db, AsyncSession):
            await cls.seed_initial_users(db)
            res = await db.execute(select(Usuario).order_by(Usuario.id.asc()))
            users = res.scalars().all()
            return [cls._model_to_dict(u) for u in users]
        return []

    @classmethod
    async def create_user(
        cls,
        nombre: str,
        email: str,
        password: str,
        rol: str,
        distrito: str = "Lima Centro",
        db: Any = None,
    ) -> dict[str, Any]:
        email_clean = email.strip().lower()
        if isinstance(db, AsyncSession):
            await cls.seed_initial_users(db)
            exists = await db.execute(select(Usuario).where(Usuario.email == email_clean))
            if exists.scalar_one_or_none() is not None:
                raise ValueError("El correo electrónico ya se encuentra registrado")

            nuevo = Usuario(
                nombre=nombre.strip(),
                email=email_clean,
                password_hash=hash_password(password),
                rol=RolUsuario(rol.strip().lower()),
                activo=True,
            )
            db.add(nuevo)
            await db.commit()
            await db.refresh(nuevo)
            res = cls._model_to_dict(nuevo)
            res["distrito"] = distrito
            return res
        raise RuntimeError("Base de datos no disponible")

    @classmethod
    async def toggle_status(cls, user_id: int, db: Any = None) -> dict[str, Any] | None:
        if isinstance(db, AsyncSession):
            res = await db.execute(select(Usuario).where(Usuario.id == user_id))
            user = res.scalar_one_or_none()
            if not user:
                return None
            user.activo = not user.activo
            await db.commit()
            await db.refresh(user)
            return cls._model_to_dict(user)
        return None

    @classmethod
    async def update_user(
        cls,
        user_id: int,
        nombre: str | None = None,
        email: str | None = None,
        rol: str | None = None,
        distrito: str | None = None,
        password: str | None = None,
        db: Any = None,
    ) -> dict[str, Any] | None:
        if isinstance(db, AsyncSession):
            res = await db.execute(select(Usuario).where(Usuario.id == user_id))
            user = res.scalar_one_or_none()
            if not user:
                return None

            if email:
                clean_email = email.strip().lower()
                other = await db.execute(
                    select(Usuario).where(Usuario.email == clean_email, Usuario.id != user_id)
                )
                if other.scalar_one_or_none() is not None:
                    raise ValueError("El correo electrónico ya está registrado por otro funcionario")
                user.email = clean_email

            if nombre:
                user.nombre = nombre.strip()
            if rol:
                user.rol = RolUsuario(rol.strip().lower())
            if password and len(password.strip()) >= 6:
                user.password_hash = hash_password(password.strip())

            await db.commit()
            await db.refresh(user)
            out = cls._model_to_dict(user)
            if distrito is not None:
                out["distrito"] = distrito.strip()
            return out
        return None

    @classmethod
    async def delete_user(cls, user_id: int, db: Any = None) -> bool:
        if isinstance(db, AsyncSession):
            res = await db.execute(select(Usuario).where(Usuario.id == user_id))
            user = res.scalar_one_or_none()
            if not user:
                return False
            await db.delete(user)
            await db.commit()
            return True
        return False

    @classmethod
    async def record_login(cls, user_id: int, db: Any = None) -> None:
        return None
