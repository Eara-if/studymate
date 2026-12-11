import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg://studymate:studymate@127.0.0.1:5432/studymate"), pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


def database():
    with Session(engine) as db:
        yield db
