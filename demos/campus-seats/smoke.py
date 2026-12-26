"""Check an empty, disposable local Campus Seats instance on its default port."""

import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = "http://127.0.0.1:8188/api/events"
visitors = [str(uuid4()) for _ in range(10)]


def call(visitor: str, method: str = "GET") -> tuple[int, bytes]:
    request = Request(
        ROOT + ("" if method == "GET" else "/3/seat"), method=method, headers={"X-Visitor": visitor}
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def reserve(visitor: str) -> int:
    return call(visitor, "PUT")[0]


if __name__ == "__main__":
    assert call("not-a-uuid")[0] == 422
    assert json.loads(call(visitors[0])[1])[-1]["remaining"] == 3, "Use an empty demo"
    try:
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(reserve, visitors))
        assert results.count(204) == 3 and results.count(409) == 7, results
        winner = visitors[results.index(204)]
        assert reserve(winner) == 204
        row = json.loads(call(winner)[1])[-1]
        assert row["remaining"] == 0 and row["reserved"]
        print("Passed: capacity, repeat booking, validation")
    finally:
        for key in visitors:
            call(key, "DELETE")
    assert json.loads(call(visitors[0])[1])[-1]["remaining"] == 3
    print("Passed: cancellation and cleanup")
