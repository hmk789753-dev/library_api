import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clean_store():
    main.reset()


def add_book(title="어린 왕자", author="생텍쥐페리"):
    return client.post("/books", json={"title": title, "author": author}).json()


def add_member(name="홍길동"):
    return client.post("/members", json={"name": name}).json()


def test_create_and_list_books():
    res = client.post("/books", json={"title": "어린 왕자", "author": "생텍쥐페리"})
    assert res.status_code == 201
    assert res.json() == {"id": 1, "title": "어린 왕자", "author": "생텍쥐페리", "available": True}
    assert len(client.get("/books").json()) == 1


def test_empty_title_rejected():
    assert client.post("/books", json={"title": "", "author": "누구"}).status_code == 422


def test_missing_book_404():
    assert client.get("/books/99").status_code == 404


def test_borrow_and_return():
    book = add_book()
    member = add_member()

    res = client.post("/loans", json={"book_id": book["id"], "member_id": member["id"]})
    assert res.status_code == 201
    loan = res.json()
    assert loan["returned_at"] is None
    assert client.get(f"/books/{book['id']}").json()["available"] is False
    assert client.get("/books", params={"available": True}).json() == []
    assert len(client.get(f"/members/{member['id']}").json()["borrowed_books"]) == 1

    res = client.post(f"/loans/{loan['id']}/return")
    assert res.status_code == 200
    assert res.json()["returned_at"] is not None
    assert client.get(f"/books/{book['id']}").json()["available"] is True
    assert client.get(f"/members/{member['id']}").json()["borrowed_books"] == []
    assert client.get("/loans", params={"active": True}).json() == []


def test_cannot_borrow_borrowed_book():
    book = add_book()
    m1, m2 = add_member("가"), add_member("나")
    client.post("/loans", json={"book_id": book["id"], "member_id": m1["id"]})
    res = client.post("/loans", json={"book_id": book["id"], "member_id": m2["id"]})
    assert res.status_code == 409


def test_cannot_return_twice():
    book = add_book()
    member = add_member()
    loan = client.post("/loans", json={"book_id": book["id"], "member_id": member["id"]}).json()
    client.post(f"/loans/{loan['id']}/return")
    assert client.post(f"/loans/{loan['id']}/return").status_code == 409


def test_borrow_with_unknown_ids_404():
    book = add_book()
    member = add_member()
    assert client.post("/loans", json={"book_id": 99, "member_id": member["id"]}).status_code == 404
    assert client.post("/loans", json={"book_id": book["id"], "member_id": 99}).status_code == 404
    assert client.post("/loans/99/return").status_code == 404
