from sqlmodel import Session, create_engine

from app.config import DATABASE_URL

# pool_pre_ping: Neon scales compute to zero and drops idle connections.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5)


def get_session():
    with Session(engine) as session:
        yield session
