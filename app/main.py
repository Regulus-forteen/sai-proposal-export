# -*- coding: utf-8 -*-
"""应用装配。测试可传入内存引擎。"""
from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from app.db import build_engine, create_all, make_session_factory
from app.modules.sai.routes.export import router as sai_export_router


def create_app(engine: Engine | None = None) -> FastAPI:
    eng = engine or build_engine()
    create_all(eng)

    application = FastAPI(title="member-space proposal service", version="0.1.0")
    application.state.engine = eng
    application.state.session_factory = make_session_factory(eng)
    application.include_router(sai_export_router)
    return application


app = create_app()
