동네 도서관 대출 API

사서는 책을 등록하고, 회원은 책을 빌리고 반납하는 API를 만든다.
- 저장은 메모리(서버를 끄면 사라짐). DB·파일 저장은 하지 않는다.

## 실행 방법

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

브라우저에서 http://127.0.0.1:8000/docs 를 열면 모든 API를 직접 호출해 볼 수 있다.

테스트: `pytest -q`

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /books | 책 등록 (사서) `{title, author}` |
| GET | /books | 책 목록 (`?available=true` 로 대출 가능한 책만) |
| GET | /books/{id} | 책 조회 |
| POST | /members | 회원 가입 `{name}` |
| GET | /members/{id} | 회원 조회 + 지금 빌린 책 |
| POST | /loans | 대출 `{book_id, member_id}` |
| POST | /loans/{id}/return | 반납 |
| GET | /loans | 대출 기록 (`?active=true` 로 반납 안 된 것만) |

오류: 없는 책·회원·대출은 404, 이미 대출 중인 책 대출이나 이미 반납한 대출 반납은 409, 빈 제목·이름은 422.
