---
name: api-conventions
description: CheckMate's API rules for the backend, the frontend and their tests, that is, the contract in docs/requirements.md section 7, error format and codes, validation, authentication, pagination, dates and moves, and how to add or change an endpoint. Use whenever an endpoint or a call to it is written, tested or reviewed.
---

# API conventions

The contract is section 7 of `docs/requirements.md`. Implement it exactly; never add, rename or drop a path, field, status or error code on your own.

## Changing the contract

An endpoint is added or changed in section 7 first, through the `docs` agent and the `requirements-change` skill, and only then in code (API-07). If you find that the contract is missing something, stop and report it.

## Requests

- Every path starts with `/api`. JSON in UTF-8.
- Authenticated calls send `Authorization: Bearer <token>`. The public endpoints are only those of API-04.
- Validation rules are in section 7.3 and in the requirements of each field. Validate on the server always; the frontend validates too for a better experience, never instead.
- Moves travel as UCI strings. Dates are ISO 8601 in UTC.
- Lists use `page` (from 0) and `size` (default 20, maximum 100) and answer `{ "items", "page", "size", "total" }`.

## Errors

Every error, with the few exceptions listed at the end of section 7.2, answers with its status and:

```json
{ "error": "English message for logs", "code": "ERROR_CODE", "fields": { "field": "CODE" } }
```

- `fields` only in `VALIDATION_ERROR`; the codes it uses are also in section 7.2.
- Codes and statuses are those of section 7.2; no others.
- A missing body, invalid JSON, a body that is not an object or wrong types: 400 `MALFORMED_REQUEST`. A field that breaks its rules: 400 `VALIDATION_ERROR`.
- Data of another user: 404 `NOT_FOUND`, never 403.
- Errors of the framework (unknown path, method not allowed, body too large) use the same format, with their codes of section 7.2.
- Unexpected errors: 500 `INTERNAL_ERROR`; details only in the log.

## Backend

- Routers are thin: validate, call the service, return a Pydantic model.
- Common exception handlers build every error body, and turn FastAPI's 422 into 400 `VALIDATION_ERROR` (broken rule) or `MALFORMED_REQUEST` (unreadable body or wrong type).
- Integration tests cover each status and error code of the endpoint.

## Frontend

- Every call goes through the client in `src/api`, which attaches the token and turns error bodies into a typed error with its `code`.
- 401 `UNAUTHENTICATED` logs the user out and opens the login screen.
- Messages come from the translation key `errors.<CODE>`, in both languages.
- Types of responses follow the objects of section 7.3.
