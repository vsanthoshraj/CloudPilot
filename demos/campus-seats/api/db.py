import os

from sqlalchemy import URL, create_engine

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="campus",
        password=os.environ["DB_PASSWORD"],
        host="db",
        database="campus",
    ),
    pool_pre_ping=True,
    pool_size=3,
    max_overflow=2,
    connect_args={"connect_timeout": 4},
)
