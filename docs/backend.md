# Backend

SynapseCore is the Folio server. The phone keeps the private library and the review schedule. This service is the public catalog: decks other people can find, and the study counts attached to those decks.

FastAPI stays. The React Native client does not decide the server language. A hosted vision call is the same job from Python or TypeScript. Python matters later, when import quality needs page cleanup, layout detection, or OCR.

## This slice

The routes match `folio-client/src/api/discovery.ts`. The app calls them only when `EXPO_PUBLIC_FOLIO_API` is set. This repo does not change the client.

Responses include `Access-Control-Allow-Origin: *` so Expo web, which runs on another port, can read them. Cookie credentials are not allowed. Tighten this before any public deployment.

`GET /health` reports `{"status": "ok"}`.

`GET /v1/decks?q=&tag=` returns `{"decks": [{"id", "title", "cardCount", "coverUrl", "tags"}]}`. `q` matches the title, case-insensitive. `tag` matches a card-tag name, case-insensitive. That is what the Search chips send (`Writing`, `Vocab`, `Math`). An empty query returns every public deck. `coverUrl` is always `null`.

`GET /v1/decks/{id}` returns a Folio JSON version 2 document. Missing decks return 404.

`POST /v1/decks` accepts the body from `toFolioJson`. The file must be Folio version 2 and `visibility` must be `"public"`. The request must send `X-User-Id`. The deck id is the upsert key. Tags are replaced in the same write. The response is 204. A deck that already has a different owner returns 403.

`DELETE /v1/decks/{id}` removes the deck, its tags, and its study rows when `X-User-Id` is that deck's owner. The response is 204. A missing deck returns 404. A different user returns 403.

`POST /v1/decks/{id}/study` accepts `{"day", "reviewed", "mastered"}`. `day` is `YYYY-MM-DD`. The response is 204 when the deck exists, and 404 when it was never published.

`GET /v1/decks/{id}/stats` returns `{"learners", "reviewed", "mastered"}`. A deck with no study posts returns zeros. A missing deck returns 404.

## Public document

The wire document is Folio JSON version 2, the same shape as `folio-client/src/domain/export.ts`. `parseFolioJson` requires `format`, `version`, and `deck.attempts` as an array.

A published deck is shared content. The app posts the whole file, including `attempts` and `targets`. Those are the author's review history and FSRS memory. The server drops them before storage and before `GET /v1/decks/{id}`. The stored document keeps the catalog fields, cards, and tags, sets `attempts` to `[]`, and omits `targets`. `copyImportedDeck` already ignores attempts and starts a fresh schedule on the phone.

Cover images stay on the device. They are not part of Folio JSON.

The phone grades cards with `ts-fsrs` in `folio-client/src/domain/schedule.ts`. This server does not grade cards.

## Study counts

`recordStudy` sends `{ day, reviewed, mastered }` and no user or device id. `reviewed` and `mastered` are sums of those session posts. `learners` is the number of posts, not the number of people. The same phone posting twice counts as two learners.

After someone copies a public deck, the session pings the new private id, not the public parent. Those posts 404 until the client sends the parent id. The server cannot tell that the private copy came from a public deck.

## Owner

Publish and delete read the user from the `X-User-Id` header. This is the requesting user until sign-in exists. The phone does not send the header yet.

`public_decks.owner_id` is the user who published that deck. `parent_id` records the Folio parent when the deck is a remix. The publisher of a remix owns the remix, including a remix of a remix. The original publisher does not.

Delete removes that deck, its tags, and its study rows. It leaves other decks alone, so a remix stays in the catalog when its parent is deleted.

An existing deck can be published again only by its owner. Someone else cannot take the row. Study posts stay open and do not carry a user.

A remix keeps the card tags it was published with. Search also indexes `Remix` when `parent_id` is set, so the remix is not the same tag set as the original. The stored Folio document is unchanged. The card tags still describe the cards. `Remix` is only a catalog label.

## Database

Postgres is the deployment database. This slice uses SQLite through SQLModel so `fastapi dev` and the tests need no extra services. The same tables move by changing the database URL.

The default file is `.data/folio.db`. Set `SYNAPSECORE_DATABASE_URL` to override it, for example `sqlite:///.data/folio.db`.

Search columns (`title`, `card_count`) and `deck_tags` live beside the stored document. The tag filter is a query on `deck_tags`, not a scan of every document.

## Later: accounts and sync

Cross-device learning is a sync log, not a second copy of this catalog. It is not built yet.

Attempts are append-only and idempotent by the client id. Card text is last write by `updated_at`. Each user's memory stays private. Studying a public deck forks it: the copy points at the public deck through `parent`. Replay FSRS on the server only when two devices graded the same target while offline. Until then the phone remains the only scheduler, and the server can store the memory row the phone already computed.

Sign-in replaces the `X-User-Id` header before any public deployment. Study counts stay anonymous until a request carries a real user.

## Later: vision import

Image import is a separate worker, not a route on this catalog process. The phone uploads a page, the server returns a job id, and a worker calls a hosted vision model. The phone reviews the cards before saving them into the local deck.

A single hosted model call does not need a Python-only stack. Add a local document pipeline — crop, deskew, layout, OCR — when that call is not good enough to turn a page into Folio cards.
