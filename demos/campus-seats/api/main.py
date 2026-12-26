"""Anonymous classroom demo. No personal information is collected."""

from typing import Annotated
from uuid import UUID

from db import engine
from fastapi import FastAPI, Header, HTTPException, Response
from sqlalchemy import text

app = FastAPI(title="Campus Seats", docs_url=None, redoc_url=None)


@app.get("/api/health")
def health() -> dict[str, str]:
    with engine.connect() as conn:
        conn.execute(text("SELECT id FROM events LIMIT 1"))
    return {"status": "ready"}


@app.get("/api/events")
def events(x_visitor: Annotated[UUID, Header()]) -> list[dict[str, object]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
            SELECT e.id, e.title, e.room, e.starts, e.capacity,
                   e.capacity - count(r.visitor) AS remaining,
                   count(*) FILTER (WHERE r.visitor = :visitor) > 0 AS reserved
            FROM events e LEFT JOIN reservations r ON e.id = r.event_id
            GROUP BY e.id ORDER BY e.id
        """),
            {"visitor": x_visitor},
        )
        return [dict(row) for row in rows.mappings()]


@app.put("/api/events/{event_id}/seat", status_code=204)
def reserve(event_id: int, x_visitor: Annotated[UUID, Header()]) -> Response:
    params = {"id": event_id, "visitor": x_visitor}
    with engine.begin() as conn:
        # Serialize reservations per session. Repeated clicks cannot claim extra seats.
        capacity = conn.scalar(text("SELECT capacity FROM events WHERE id=:id FOR UPDATE"), params)
        if capacity is None:
            raise HTTPException(404, "Unknown session")
        if not conn.scalar(
            text("""
            SELECT 1 FROM reservations WHERE event_id=:id AND visitor=:visitor
        """),
            params,
        ):
            if (
                conn.scalar(text("SELECT count(*) FROM reservations WHERE event_id=:id"), params)
                >= capacity
            ):
                raise HTTPException(409, "The last seat has just been booked.")
            conn.execute(text("INSERT INTO reservations VALUES (:id,:visitor)"), params)
    return Response(status_code=204)


@app.delete("/api/events/{event_id}/seat", status_code=204)
def release(event_id: int, x_visitor: Annotated[UUID, Header()]) -> Response:
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM reservations WHERE event_id=:id AND visitor=:visitor"),
            {"id": event_id, "visitor": x_visitor},
        )
    return Response(status_code=204)
