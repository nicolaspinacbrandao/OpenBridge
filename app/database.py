from __future__ import annotations

import base64
import hashlib
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Iterator
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import get_settings

settings = get_settings()
url = settings.database_url
if url.startswith("postgres://"):
    url = "postgresql+psycopg://" + url[len("postgres://"):]
elif url.startswith("postgresql://"):
    url = "postgresql+psycopg://" + url[len("postgresql://"):]

engine_options = {"pool_pre_ping": True}
if url.startswith("sqlite:"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class GitHubCredential(Base):
    __tablename__ = "github_credentials"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    encrypted_token: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    repository_url: Mapped[str] = mapped_column(String(500))
    full_name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    default_branch: Mapped[str] = mapped_column(String(255), default="main")
    language: Mapped[str] = mapped_column(String(100), default="Não detectada")
    stars: Mapped[int] = mapped_column(Integer, default=0)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    files_analyzed: Mapped[int] = mapped_column(Integer, default=0)
    tree_files: Mapped[int] = mapped_column(Integer, default=0)
    snapshot_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    analysis_text: Mapped[str] = mapped_column(Text, default="")
    findings_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class UsageEvent(Base):
    __tablename__ = "usage_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(50), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


def init_db() -> None:
    Base.metadata.create_all(engine)


@contextmanager
def db_session() -> Iterator:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=64)
    return "scrypt$16384$8$1$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n, r, p, salt_text, digest_text = encoded.split("$", 5)
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
        return secrets.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(email: str, password: str) -> dict:
    with db_session() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            raise ValueError("Já existe uma conta com este e-mail.")
        user = User(email=email, password_hash=hash_password(password))
        db.add(user)
        try:
            db.flush()
        except IntegrityError as exc:
            raise ValueError("Já existe uma conta com este e-mail.") from exc
        return {"id": user.id, "email": user.email, "created_at": user.created_at.isoformat()}


def authenticate_user(email: str, password: str) -> dict | None:
    with db_session() as db:
        user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
        if not user or not verify_password(password, user.password_hash):
            return None
        return {"id": user.id, "email": user.email, "created_at": user.created_at.isoformat()}


def create_session(user_id: str, session_days: int) -> str:
    raw = secrets.token_urlsafe(36)
    with db_session() as db:
        db.add(AuthSession(
            user_id=user_id,
            token_hash=token_digest(raw),
            expires_at=utc_now() + timedelta(days=session_days),
        ))
    return raw


def get_session_user(raw_token: str | None) -> dict | None:
    if not raw_token or len(raw_token) > 200:
        return None
    with db_session() as db:
        row = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.token_hash == token_digest(raw_token))
        ).first()
        if not row:
            return None
        auth_session, user = row
        expires = auth_session.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= utc_now() or not user.is_active:
            db.delete(auth_session)
            return None
        return {"id": user.id, "email": user.email, "created_at": user.created_at.isoformat()}


def delete_session(raw_token: str | None) -> None:
    if not raw_token:
        return
    with db_session() as db:
        row = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_digest(raw_token)))
        if row:
            db.delete(row)


def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest())
    return Fernet(key)


def save_github_credential(user_id: str, token: str) -> None:
    encrypted = _fernet().encrypt(token.encode()).decode()
    with db_session() as db:
        record = db.get(GitHubCredential, user_id)
        if record:
            record.encrypted_token = encrypted
            record.updated_at = utc_now()
        else:
            db.add(GitHubCredential(user_id=user_id, encrypted_token=encrypted))


def get_github_credential(user_id: str) -> str | None:
    with db_session() as db:
        record = db.get(GitHubCredential, user_id)
        if not record:
            return None
        try:
            return _fernet().decrypt(record.encrypted_token.encode()).decode()
        except (InvalidToken, ValueError):
            return None


def delete_github_credential(user_id: str) -> None:
    with db_session() as db:
        record = db.get(GitHubCredential, user_id)
        if record:
            db.delete(record)


def record_usage(
    user_id: str,
    action: str,
    daily_limit: int,
    global_daily_limit: int = 500,
) -> bool:
    """Enforce both per-user feature quota and an instance-wide rolling cap."""
    cutoff = utc_now() - timedelta(hours=24)
    with db_session() as db:
        global_count = db.scalar(
            select(func.count(UsageEvent.id)).where(UsageEvent.created_at >= cutoff)
        ) or 0
        if global_count >= global_daily_limit:
            return False
        user_count = db.scalar(
            select(func.count(UsageEvent.id)).where(
                UsageEvent.user_id == user_id,
                UsageEvent.action == action,
                UsageEvent.created_at >= cutoff,
            )
        ) or 0
        if user_count >= daily_limit:
            return False
        db.add(UsageEvent(user_id=user_id, action=action))
        return True


def save_project(user_id: str, repository_url: str, metadata: dict, snapshot_id: str) -> str:
    import json
    with db_session() as db:
        existing = db.scalar(
            select(Project)
            .where(Project.user_id == user_id, Project.full_name == metadata["full_name"])
            .order_by(Project.updated_at.desc())
        )
        if existing:
            project = existing
        else:
            project = Project(user_id=user_id, full_name=metadata["full_name"], repository_url=repository_url)
            db.add(project)
        project.repository_url = repository_url
        project.full_name = metadata["full_name"]
        project.description = metadata.get("description", "")
        project.default_branch = metadata.get("default_branch", "main")
        project.language = metadata.get("language", "Não detectada")
        project.stars = int(metadata.get("stars", 0))
        project.is_private = bool(metadata.get("private", False))
        project.files_analyzed = int(metadata.get("files_analyzed", 0))
        project.tree_files = int(metadata.get("tree_files", 0))
        project.snapshot_id = snapshot_id
        project.findings_json = json.dumps(metadata.get("findings", []), ensure_ascii=False)
        db.flush()
        return project.id


def save_project_analysis(user_id: str, project_id: str, analysis_text: str) -> None:
    with db_session() as db:
        project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user_id))
        if project:
            project.analysis_text = analysis_text[:120000]
            project.updated_at = utc_now()


def list_projects(user_id: str) -> list[dict]:
    import json
    with db_session() as db:
        rows = db.scalars(
            select(Project).where(Project.user_id == user_id).order_by(Project.updated_at.desc()).limit(50)
        ).all()
        return [{
            "id": p.id, "full_name": p.full_name, "repository_url": p.repository_url,
            "description": p.description, "language": p.language, "default_branch": p.default_branch,
            "stars": p.stars, "is_private": p.is_private, "files_analyzed": p.files_analyzed,
            "tree_files": p.tree_files, "analysis_text": p.analysis_text,
            "findings": json.loads(p.findings_json or "[]"),
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        } for p in rows]


def delete_project(user_id: str, project_id: str) -> bool:
    with db_session() as db:
        project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user_id))
        if not project:
            return False
        db.delete(project)
        return True
