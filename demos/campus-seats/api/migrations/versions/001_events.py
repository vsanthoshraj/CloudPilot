"""Create demo sessions and reservations."""

from alembic import op

revision = "001"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE events (
            id integer PRIMARY KEY, title text NOT NULL, room text NOT NULL,
            starts text NOT NULL, capacity integer NOT NULL CHECK(capacity > 0)
        )
    """)
    op.execute("""
        CREATE TABLE reservations (
            event_id integer NOT NULL REFERENCES events(id),
            visitor uuid NOT NULL,
            PRIMARY KEY (event_id, visitor)
        )
    """)
    op.execute("""
        INSERT INTO events VALUES
        (1, 'Design for everyone', 'Studio 1', '10:00', 12),
        (2, 'Ship your first API', 'Lab 03', '11:30', 8),
        (3, 'Robotics live', 'Theatre', '14:00', 3)
    """)


def downgrade() -> None:
    op.drop_table("reservations")
    op.drop_table("events")
