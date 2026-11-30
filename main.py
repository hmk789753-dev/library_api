"""동네 도서관 대출 API.

사서는 책을 등록하고, 회원은 책을 빌리고 반납한다.
모든 데이터는 메모리에만 저장되므로 서버를 끄면 사라진다.
"""

from datetime import datetime

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(title="동네 도서관 대출 API")


# ---------- 모델 ----------

class BookCreate(BaseModel):
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)


class Book(BookCreate):
    id: int
    available: bool = True


class MemberCreate(BaseModel):
    name: str = Field(min_length=1)


class Member(MemberCreate):
    id: int


class MemberDetail(Member):
    borrowed_books: list[Book]


class LoanCreate(BaseModel):
    book_id: int
    member_id: int


class Loan(LoanCreate):
    id: int
    borrowed_at: datetime
    returned_at: datetime | None = None


# ---------- 메모리 저장소 ----------

books: dict[int, Book] = {}
members: dict[int, Member] = {}
loans: dict[int, Loan] = {}
_next_id = {"book": 1, "member": 1, "loan": 1}


def _new_id(kind: str) -> int:
    new_id = _next_id[kind]
    _next_id[kind] += 1
    return new_id


def reset() -> None:
    """저장소를 비운다 (테스트용)."""
    books.clear()
    members.clear()
    loans.clear()
    for kind in _next_id:
        _next_id[kind] = 1


def _get_or_404(store: dict, item_id: int, label: str):
    item = store.get(item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} {item_id}번을 찾을 수 없습니다.")
    return item


# ---------- 사서: 책 ----------

@app.post("/books", response_model=Book, status_code=status.HTTP_201_CREATED, tags=["librarian"])
def create_book(data: BookCreate):
    book = Book(id=_new_id("book"), **data.model_dump())
    books[book.id] = book
    return book


@app.get("/books", response_model=list[Book], tags=["books"])
def list_books(available: bool | None = None):
    result = list(books.values())
    if available is not None:
        result = [b for b in result if b.available == available]
    return result


@app.get("/books/{book_id}", response_model=Book, tags=["books"])
def get_book(book_id: int):
    return _get_or_404(books, book_id, "책")


# ---------- 회원 ----------

@app.post("/members", response_model=Member, status_code=status.HTTP_201_CREATED, tags=["member"])
def create_member(data: MemberCreate):
    member = Member(id=_new_id("member"), **data.model_dump())
    members[member.id] = member
    return member


@app.get("/members/{member_id}", response_model=MemberDetail, tags=["member"])
def get_member(member_id: int):
    member = _get_or_404(members, member_id, "회원")
    borrowed = [
        books[loan.book_id]
        for loan in loans.values()
        if loan.member_id == member_id and loan.returned_at is None
    ]
    return MemberDetail(**member.model_dump(), borrowed_books=borrowed)


# ---------- 회원: 대출/반납 ----------

@app.post("/loans", response_model=Loan, status_code=status.HTTP_201_CREATED, tags=["member"])
def borrow_book(data: LoanCreate):
    book = _get_or_404(books, data.book_id, "책")
    _get_or_404(members, data.member_id, "회원")
    if not book.available:
        raise HTTPException(status.HTTP_409_CONFLICT, f"책 {book.id}번은 이미 대출 중입니다.")

    book.available = False
    loan = Loan(id=_new_id("loan"), borrowed_at=datetime.now(), **data.model_dump())
    loans[loan.id] = loan
    return loan


@app.post("/loans/{loan_id}/return", response_model=Loan, tags=["member"])
def return_book(loan_id: int):
    loan = _get_or_404(loans, loan_id, "대출")
    if loan.returned_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"대출 {loan_id}번은 이미 반납되었습니다.")

    loan.returned_at = datetime.now()
    books[loan.book_id].available = True
    return loan


@app.get("/loans", response_model=list[Loan], tags=["member"])
def list_loans(active: bool | None = None):
    result = list(loans.values())
    if active is not None:
        result = [l for l in result if (l.returned_at is None) == active]
    return result
