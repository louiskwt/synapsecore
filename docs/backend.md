# Backend

SynapseCore is the Folio server. The phone keeps the private library and the review schedule. This service is the public catalog: decks other people can find, and the study counts attached to those decks.

FastAPI stays. The React Native client does not decide the server language. A hosted vision call is the same job from Python or TypeScript. Python matters later, when import quality needs page cleanup, layout detection, or OCR.

## This slice

The routes match `folio-client/src/api/discovery.ts`. The app calls them only when `EXPO_PUBLIC_FOLIO_API` is set, and it sends `Authorization: Bearer` from the session stored on the phone.

Responses include `Access-Control-Allow-Origin: *` so Expo web, which runs on another port, can read them. Cookie credentials are not allowed. The bearer token is a header, so `*` stays valid. Tighten the origin list before any public deployment.

`GET /health` reports `{"status": "ok"}`. It does not require a session.

`POST /v1/auth/register` accepts `{email, password, name, inviteCode}`. The password is at least 8 characters. `inviteCode` must match `SYNAPSECORE_INVITE_CODE`. A wrong code, or a server with no code set, returns 403. A duplicate email returns 409. The response is `{token, user: {id, email, name}}`. The token is shown once. The server stores its SHA-256.

`POST /v1/auth/login` accepts `{email, password}`. A wrong email or password returns 401. The response matches register. A session lasts 30 days.

`POST /v1/auth/logout` requires the bearer token and returns 204.

`GET /v1/auth/me` requires the bearer token and returns `{id, email, name}`.

Every other `/v1` route requires `Authorization: Bearer`. A missing, unknown, or expired token returns 401.

`GET /v1/push/vapid` is public and returns `{publicKey}`. It is 503 when `VAPID_PUBLIC_KEY` is unset. The client uses that key with the Web Push API.

`POST /v1/push/subscribe` accepts `{endpoint, p256dh, auth}` and upserts by endpoint. `POST /v1/push/unsubscribe` accepts `{endpoint}` and deletes that row when it belongs to the session user. Both return 204.

`PUT /v1/reminders` accepts `{nextPracticeDue, nextReviewDue, practiceWaiting, reviewWaiting, timezone, studyHourMinutes}`. Those are timestamps and counts from the phone. Card text never arrives. `GET /v1/reminders` returns the stored snapshot, or 404 when none exists.

Reminders are a second Railway service, not the catalog process. `uv run synapsecore-reminders` (or `python -m synapsecore.jobs.due_reminders`) should run every 15–30 minutes with the same `SYNAPSECORE_DATABASE_URL`, plus `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, and `VAPID_SUBJECT` (`mailto:`). The job sends at most one daily push at the learner's study hour if Practice or Review is due, and at most one extra Review ping later that day before 21:00 local. It stays silent when they are caught up. Learning-step minutes never get their own ping.

Generate VAPID keys once (`npx web-push generate-vapid-keys` or `vapid --gen`) and store them in the host env. The private key never goes in the Expo app.

`GET /v1/decks?q=&tag=` returns `{"decks": [{"id", "title", "cardCount", "coverUrl", "tags"}]}`. `q` matches the title, case-insensitive. `tag` matches a card-tag name, case-insensitive. That is what the Search chips send (`Writing`, `Vocab`, `Math`). An empty query returns every public deck. `coverUrl` is always `null`.

`GET /v1/decks/{id}` returns a Folio JSON version 2 document. Missing decks return 404.

`POST /v1/decks` accepts the body from `toFolioJson`. The file must be Folio version 2 and `visibility` must be `"public"`. The owner is the session user. The deck id is the upsert key. Tags are replaced in the same write. The response is 204. A deck that already has a different owner returns 403.

`DELETE /v1/decks/{id}` removes the deck, its tags, and its study rows when the session user is that deck's owner. The response is 204. A missing deck returns 404. A different user returns 403.

`POST /v1/decks/{id}/study` accepts `{"day", "reviewed", "mastered"}`. `day` is `YYYY-MM-DD`. The response is 204 when the deck exists, and 404 when it was never published. The caller must be signed in. The study row does not store the user.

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

Publish and delete use the user id from the bearer session. `X-User-Id` is not read.

`public_decks.owner_id` is the user who published that deck. `parent_id` records the Folio parent when the deck is a remix. The publisher of a remix owns the remix, including a remix of a remix. The original publisher does not.

Delete removes that deck, its tags, and its study rows. It leaves other decks alone, so a remix stays in the catalog when its parent is deleted.

An existing deck can be published again only by its owner. Someone else cannot take the row. Study posts require a session and do not carry a user. `learners` is still the number of posts.

A remix keeps the card tags it was published with. Search also indexes `Remix` when `parent_id` is set, so the remix is not the same tag set as the original. The stored Folio document is unchanged. The card tags still describe the cards. `Remix` is only a catalog label.

## Database

Postgres is the deployment database. This slice uses SQLite through SQLModel so `fastapi dev` and the tests need no extra services. The same tables move by changing the database URL.

The default file is `.data/folio.db`. Set `SYNAPSECORE_DATABASE_URL` to override it, for example `sqlite:///.data/folio.db`. A `postgres://` or `postgresql://` URL is rewritten to `postgresql+psycopg://` so Railway's connection string uses the psycopg driver.

`users` and `sessions` are created with the deck tables. Set `SYNAPSECORE_INVITE_CODE` before anyone can register. Share that code with testers outside the app. They type it on the create-account form. It is not an `EXPO_PUBLIC_` value.

Search columns (`title`, `card_count`) and `deck_tags` live beside the stored document. The tag filter is a query on `deck_tags`, not a scan of every document.

## Later: sync

Cross-device learning is a sync log, not a second copy of this catalog. It is not built yet.

Attempts are append-only and idempotent by the client id. Card text is last write by `updated_at`. Each user's memory stays private. Studying a public deck forks it: the copy points at the public deck through `parent`. Replay FSRS on the server only when two devices graded the same target while offline. Until then the phone remains the only scheduler, and the server can store the memory row the phone already computed.

Catalog sign-in is the session above. Study counts stay anonymous post totals.

## Later: vision import

Image import is a separate worker, not a route on this catalog process. The phone uploads a page, the server returns a job id, and a worker calls a hosted vision model. The phone reviews the cards before saving them into the local deck.

A single hosted model call does not need a Python-only stack. Add a local document pipeline — crop, deskew, layout, OCR — when that call is not good enough to turn a page into Folio cards.
