# Tools

Tools are plain functions that a future agent can call. Each takes a Pydantic
input model and returns either a Pydantic output model or a `ToolError`.
The first one, `list_matches` in `src/matchmind/tools/matches.py`, is the
pattern to follow.

## Conventions

- **Failures are returned, not raised.** API failures come back as a
  `ToolError`, so the agent can react to them. Invalid input is different:
  building the input model raises Pydantic's `ValidationError`.
- **Descriptions are for the agent.** Field descriptions on the input model
  should say which values are valid and give an example.
- **No library error text in a `ToolError`.** Return a fixed message and log
  the cause. For connection failures, log only the error type, because the
  full message can quote request headers, including the API key.
- **Pass on the API's own guidance.** Its error responses list valid values
  and hints that help the agent correct its call.
- **Accept an optional `client`.** Tests use it to pass a mocked HTTP client.

## Error codes

| `error` | Meaning |
|---|---|
| `missing_api_key` | `WHISTLEPRINT_API_KEY` is not set |
| `api_error` | The API returned an HTTP error; `detail` has its guidance |
| `api_unreachable` | Connection failure or timeout |
| `invalid_response` | The response didn't match the expected format |

## The match API

- Spec: <https://football.whistleprint.dev/openapi.json>. Check it before
  writing a model, especially for which fields can be null.
- The key goes in the `X-API-Key` header.
- The spec gives a limit of 120 read requests per 60 seconds.
- `kickoff_at` can be null, and `first_goal_minute` is a string such as
  `"45+4"`.
- Seasons are `2026-2027` or `2026`, depending on the competition.
- For the next page, send `next_cursor` back as `cursor` with the same filters.
- `/matches` can also filter by team, status, round, stage and date range.
  `list_matches` doesn't expose these yet.

## HTTP client

We use `httpx2`, not `httpx`: Starlette's test client deprecated `httpx`.
Import it as `httpx2`.

## Adding a tool

1. Check the endpoint in the spec.
2. Add a module in `src/matchmind/tools/` with input and output models and the
   function.
3. Add tests using `httpx2.MockTransport`, covering success and each error.
   See `tests/test_matches.py`, including the fixture that ignores your local
   `.env`.
4. Run it once against the live API, since mocks only prove it matches your
   assumptions.
