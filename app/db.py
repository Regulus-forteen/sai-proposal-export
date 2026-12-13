# -*- coding: utf-8 -*-
"""数据库引擎与会话工厂。生产由环境变量 DATABASE_URL 提供 PostgreSQL DSN。"""
from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base


def build_engine(url: str | None = None) -> Engine:
    dsn = url or os.environ.get("DATABASE_URL") or "sqlite+pysqlite:///:memory:"
    kwargs: dict = {"future": True}
    if dsn.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(dsn, **kwargs)


def create_all(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
