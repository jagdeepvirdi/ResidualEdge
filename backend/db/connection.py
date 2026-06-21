from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

import config

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        kwargs: dict = {}
        if "postgresql" in config.DATABASE_URL:
            kwargs["pool_pre_ping"] = True
            kwargs["pool_size"] = 5
        _engine = create_engine(config.DATABASE_URL, **kwargs)
    return _engine


def get_session() -> Session:
    return sessionmaker(bind=get_engine())()


def init_db() -> None:
    from db.models import metadata
    metadata.create_all(get_engine())
