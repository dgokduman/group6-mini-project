# Paper Favorites

Cloud Computing mini project, group 6. It's a REST API written in Python/Flask, it uses a PostgreSQL database on Cloud SQL and runs on Google Cloud Run. Every push to `main` gets tested and deployed automatically with GitHub Actions.

**Topic:** an app for finding and saving academic papers. Users search papers through the [OpenAlex](https://openalex.org) API, save the ones they like as favorites with a note, and can look at other people's favorites if their account is public.

**Try it:** [the web page](https://api-snvnnfbotq-nw.a.run.app/) · [API docs (Swagger)](https://api-snvnnfbotq-nw.a.run.app/docs) · [health check](https://api-snvnnfbotq-nw.a.run.app/health)

Everything from our plan is done now: user accounts, login, roles, public/private accounts, [paper search](#papers), [favorites](#favorites) and the [OpenAlex](#openalex-external-rest-service) client.

## What it does

### Features

- Search papers by keyword (OpenAlex `/works` endpoint, free, with a free API key for a bigger daily budget)
- See the details of a paper (title, authors, year, DOI, citation count, open access link)
- Save papers to your favorites and add a note to each one
- Every account is either **public** or **private**
  - public: any logged in user can see your favorites
  - private: only you (and admins) can see them
- Only you (or an admin) can change or delete your favorites
- A simple [web page](#web-page) at `/` for all of this, the API itself is documented at `/docs`

### Access rules

You can see someone's favorites if one of these is true:

1. they're your own
2. you're an admin
3. the account is public

Otherwise you get `403 This account is private`. Editing and deleting is always owner or admin only. All of these endpoints need you to be logged in.

### Tables

- `users`: accounts, with an `is_private` column (default false)
- `papers`: a cache of papers we got from OpenAlex, so we don't ask for the same paper again and again
- `favorites`: `user_id`, `paper_id`, `note`, `created_at` (a user can save a paper only once)

## How it works

```
client (browser / curl / postman)
   |
   | https
   v
Cloud Run "api"  (flask + gunicorn)  ---->  OpenAlex API
   |
   | cloud sql connector
   v
Cloud SQL (PostgreSQL 17)
   ^
   | runs migrations before every deploy
Cloud Run job "migrate"
```

- Secrets (database URLs, JWT key, OpenAlex API key) are kept in **Secret Manager**, not in the code.
- Docker images are pushed to **Artifact Registry**, one image per commit.
- The API uses **flask-smorest**, so the Swagger docs are generated from the code. You can open them at `/docs`.

## Which part covers which requirement

| Requirement | Where |
|---|---|
| REST API with CRUD + proper status codes | `app/resources/` (we use 200, 201, 204, 400, 401, 403, 404, 409, 422, 429, 502, 504) |
| External REST service | OpenAlex, `app/services/papers.py` (search, paper details, cache) on top of `app/services/external_api.py` |
| Cloud database | Cloud SQL PostgreSQL, models in `app/models/`, migrations in `migrations/` |
| Documentation | docstrings in the code, this README, Swagger at `/docs` |
| Option 2: HTTPS | Cloud Run only serves HTTPS, the certificate is managed by Google |
| Option 2: hash based auth | `app/security.py`, passwords are hashed with Argon2id |
| Option 2: user accounts + access management | `app/resources/auth.py` and `users.py`, roles are `user` and `admin`. Public/private accounts with `PATCH /me` (`app/resources/me.py`) |
| Option 2: role based DB policies | `db/roles.sql`, the API's DB user can't create/alter/drop tables |

## Folder structure

```
app/
  __init__.py      creates the flask app (app factory)
  config.py        settings, read from env variables
  extensions.py    db, migrations, jwt, rate limiter
  security.py      password hashing + role checks
  cli.py           extra flask commands (make someone admin)
  models/          database tables
  schemas/         input validation / output format
  resources/       the endpoints (ui.py serves the web page)
  static/          the web page: index.html, app.js, style.css
  services/        external API client
migrations/        alembic migrations
db/                database roles
tests/             pytest tests
scripts/           google cloud setup
.github/workflows/ CI and deploy
```

## Running it locally

You need Python 3.12 and Docker Desktop.

```bash
cp .env.example .env    # fill in the values, you can generate them with: openssl rand -hex 32
docker compose up --build
```

This starts Postgres, runs the migrations and then starts the API:

- Web page: http://127.0.0.1:8080
- API info: http://127.0.0.1:8080/api
- Swagger: http://127.0.0.1:8080/docs

`docker compose down -v` wipes the local database.

### Tests

The tests use an in-memory SQLite database, so you don't need Docker to run them.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

pytest
ruff check .
ruff format --check .
```

### Demo data

```bash
docker compose exec api flask seed      # asks for a password for the demo accounts
```

Creates `alice@example.com` (public), `bob@example.com` (private) and `admin@example.com` (admin), all with the password you type, plus a few favorites. The papers come from one real OpenAlex search for "cloud computing" (`--query` to change it). Running it again skips what already exists.

On prod (please only demo accounts there) it runs from your own computer through the Cloud SQL proxy, like in [First admin on the deployed version](#first-admin-on-the-deployed-version). You need the `app_rw` password from the `database-url` secret:

```bash
cloud-sql-proxy --gcloud-auth --address 127.0.0.1 --port 5433 <project-id>:europe-west2:g6-db &
DATABASE_URL="postgresql+psycopg://app_rw:<password>@127.0.0.1:5433/app" \
EXTERNAL_API_BASE_URL=https://api.openalex.org \
MIGRATIONS_ONLY=1 \
flask --app wsgi seed
```

(`MIGRATIONS_ONLY=1` only means the command doesn't need the JWT key, seed doesn't make tokens.)

### Making a user admin

Register normally, then run:

```bash
docker compose exec api flask users promote you@example.com
```

## Endpoints

| Method | Path | Who can call it | What it does |
|---|---|---|---|
| GET | `/` | anyone | the [web page](#web-page) |
| GET | `/api` | anyone | basic info + link to docs |
| GET | `/health` | anyone | checks the app and the database |
| POST | `/auth/register` | anyone | create an account |
| POST | `/auth/login` | anyone | returns a JWT (valid for 1 hour) |
| GET | `/auth/me` | logged in | your own account |
| PATCH | `/me` | logged in | change your name or make your account private/public (`{"is_private": true}`) |
| GET | `/users/` | admin | list all users |
| GET | `/users/public` | logged in | public accounts, only `id` and `name` (to find someone and open `/users/<id>/favorites`) |
| GET | `/users/<id>` | that user or admin | get one user |
| PATCH | `/users/<id>` | that user or admin | change name, password, role (admin only) or `is_private` (so an admin can make any account private or public) |
| DELETE | `/users/<id>` | that user or admin | delete the account |

Protected endpoints need the header `Authorization: Bearer <token>`. If you change your own password you also have to send `current_password`.

Quick test with curl:

```bash
curl -X POST http://127.0.0.1:8080/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email": "ali@example.com", "name": "Ali", "password": "s3cure-pass"}'

curl -X POST http://127.0.0.1:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email": "ali@example.com", "password": "s3cure-pass"}'
# copy the access_token from the response

curl http://127.0.0.1:8080/auth/me -H 'Authorization: Bearer <token>'
```

All errors come back in the same format, for example:

```json
{"code": 404, "status": "Not Found", "message": "User not found."}
```

### Papers

Search papers on OpenAlex and open one paper. Both need login, so random people can't use up our OpenAlex budget. The endpoints are in `app/resources/papers.py`, the OpenAlex part they call is in `app/services/papers.py` (see [OpenAlex](#openalex-external-rest-service)).

| Method | Path | Who can call it | Responses |
|---|---|---|---|
| GET | `/papers/search?q=...&page=1&per_page=10` | logged in | 200, 422 bad input, 429 too many searches, 502/504 OpenAlex problems |
| GET | `/papers/<id>` | logged in | 200, 400 not an OpenAlex id, 404 paper doesn't exist, 502/504 |

- `q` is required. `page` starts at 1, `per_page` is 1 to 25 (default 10). OpenAlex only lets you page through the first 10,000 results, so asking for more gives 422 instead of a confusing 502.
- Search returns `{"results": [...], "total": ..., "page": ..., "per_page": ...}`. `total` is how many papers OpenAlex found overall.
- Every paper in the search results is saved in our `papers` table. So opening one of them with `/papers/<id>`, or adding it to your favorites, doesn't ask OpenAlex again.
- Search is limited to 30 requests per minute per IP, because each search costs OpenAlex budget.
- The paper id is the short OpenAlex id, like `W1981616524` (the `id` you get from search).

```bash
curl 'http://127.0.0.1:8080/papers/search?q=serverless%20computing&per_page=3' -H 'Authorization: Bearer <token>'

curl http://127.0.0.1:8080/papers/W3178064249 -H 'Authorization: Bearer <token>'
```

### Favorites

A favorite is a paper a user saved, with an optional note (max 500 characters). Every favorite comes back with the paper inside it. The code is in `app/resources/favorites.py`, the access rules in `app/permissions.py`.

| Method | Path | Who can call it | Responses |
|---|---|---|---|
| GET | `/favorites` | logged in, only your own | 200 (newest first) |
| POST | `/favorites` | logged in | 201, 404 paper doesn't exist, 409 already saved, 422 bad input |
| GET | `/favorites/<id>` | owner, admin, or anyone if the owner is public | 200, 403, 404 |
| PATCH | `/favorites/<id>` | owner or admin | 200, 403, 404, 422 |
| DELETE | `/favorites/<id>` | owner or admin | 204, 403, 404 |
| GET | `/users/<id>/favorites` | that user, admin, or anyone if the account is public | 200, 403 `This account is private.`, 404 |

- `POST /favorites` takes `{"paper_id": "W1981616524", "note": "..."}`. The paper id is the short OpenAlex id, same rule as `/papers/<id>` (`w1981616524` works too and is saved as `W1981616524`). The paper is saved in our `papers` table the first time, so saving it again (or by someone else) doesn't ask OpenAlex again.
- The owner is always the logged in user from the token. Sending a `user_id` in the body gives 422.
- A user can save a paper only once (409). After deleting it you can save it again.
- `PATCH` only changes the note, `{"note": null}` removes it.
- Being public only means others can **see** your favorites. Changing and deleting is always owner or admin only.

```bash
curl -X POST http://127.0.0.1:8080/favorites \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer <token>' \
  -d '{"paper_id": "W1981616524", "note": "read for the exam"}'

curl http://127.0.0.1:8080/users/1/favorites -H 'Authorization: Bearer <token>'
```

## Web page

Opening the service URL shows a small web app, so the API can be used without Swagger. It's plain HTML, CSS and JavaScript in `app/static/` (no framework, no npm, no build step), served by Flask from the same Cloud Run service. So there's no second deploy and no CORS: the page calls the same endpoints you see in `/docs`.

| Screen | What you can do | Endpoints |
|---|---|---|
| Login | log in or create an account | `POST /auth/login`, `POST /auth/register`, `GET /auth/me` |
| Search | search, open a paper, add it to favorites with a note | `GET /papers/search`, `GET /papers/<id>`, `POST /favorites` |
| My favorites | change the note, remove | `GET /favorites`, `PATCH` / `DELETE /favorites/<id>` |
| People | public accounts and what they saved | `GET /users/public`, `GET /users/<id>/favorites` |
| Settings | name, public/private | `PATCH /me` |
| Admin (admins only) | every account, open anyone's favorites | `GET /users/`, `GET /users/<id>/favorites` |

How it works:

- `app/resources/ui.py` returns `index.html` for `/`. It's a plain Flask blueprint, so it's not in the API docs. The API info that used to be at `/` is at `/api` now.
- All requests go through one `api()` function in `app.js`. It adds the token, turns errors into a readable message (422 field errors, 429, and 502/504 when OpenAlex has a problem) and goes back to the login screen on a 401.
- The token is kept in `sessionStorage`, so it's gone when the tab is closed. It's never in the URL or in `localStorage`.
- A private account shows "This account is private." in People instead of the favorites, that's the 403 from the API.

Security:

- Text from the API is only ever set with `textContent`, never `innerHTML`. Paper titles come from OpenAlex and notes come from users, so a note like `<img src=x onerror=alert(1)>` is shown as plain text.
- The page is sent with `Content-Security-Policy: default-src 'self'; ...`, so the browser only runs our own `app.js`. There are no inline scripts or `onclick` attributes. Swagger at `/docs` loads from a CDN, so the header is only on the page.
- Only `http(s)://` links (DOI, free full text) are clickable, and they open with `rel="noopener noreferrer"`.

`tests/test_ui.py` checks that the page and its files are served with these headers. The page itself was tested in Chrome with this checklist (locally with `docker compose up --build`, and on prod after the merge):

1. register, log out, log in (also a taken email and a wrong password)
2. search "cloud computing", go to page 2, open a paper, add it with a note, add it again (409)
3. change the note, remove the favorite
4. People: open a public account's favorites, then one that went private in the meantime (403 message)
5. Settings: make yourself private, you're gone from People for the others
6. a note `<img src=x onerror=alert(1)>` is shown as text, nothing pops up
7. a broken or expired token goes back to the login screen

## OpenAlex (external REST service)

[OpenAlex](https://openalex.org) is a free, open catalog of scientific papers with a REST API ([docs](https://docs.openalex.org)). We use two of its endpoints:

| What | OpenAlex request | Used by |
|---|---|---|
| search | `GET /works?search=<q>&page=<n>&per_page=<n>&select=...` | `GET /papers/search` |
| one paper | `GET /works/W1981616524?select=...` | `GET /papers/<id>`, `POST /favorites` |

The code is in two files:

- `app/services/external_api.py`: `fetch_json()` does the HTTP call (one shared session, 5 second timeout) and turns problems into exceptions.
- `app/services/papers.py`: the OpenAlex specific part. `search_papers()` and `get_or_fetch_paper()` are what the endpoints call, they never call OpenAlex themselves. `parse_work()` turns OpenAlex JSON into our fields:

| Our field | From OpenAlex |
|---|---|
| `id` | `id`, shortened from `https://openalex.org/W1981616524` to `W1981616524` |
| `title` | `display_name` |
| `publication_year`, `doi`, `cited_by_count` | same names |
| `open_access_url` | `open_access.oa_url` |
| `authors` | first 5 of `authorships[].author.display_name` |

### Budget and caching

OpenAlex has a daily budget in USD: without a key it's $0.10/day shared by everyone on the same IP (on Cloud Run that includes other Google customers), with a free key $1/day. A search costs $0.001. So we try hard not to waste calls:

- **`select=`**: OpenAlex only sends the 7 fields we store, so responses are small and fast.
- **API key**: `OPENALEX_API_KEY` is sent as `api_key` when it's set (Secret Manager on prod, your own free key in `.env` locally).
- **Cache in the `papers` table**: every paper we get, also from search results, is saved. `get_or_fetch_paper()` looks there first, so adding a paper you just found to your favorites, or opening the same paper again, costs nothing. A cached paper is refreshed after 7 days (`CACHE_MAX_AGE`) so citation counts stay roughly up to date.
- Search needs login, so random people can't use up the budget, and it's capped at 25 results per page.

### When OpenAlex has problems

| What happens | What the client gets |
|---|---|
| OpenAlex takes longer than 5 seconds | `504 Gateway Timeout` |
| OpenAlex is down, answers 5xx or 429 (budget used up), or sends broken JSON | `502 Bad Gateway` |
| the paper id doesn't exist on OpenAlex | `404 Paper not found.` |
| the id doesn't look like `W123...` | `404`, and it's never sent to OpenAlex |
| OpenAlex is down but we have an old copy of the paper | `200` with the cached copy |

The 502/504 mapping is in `app/__init__.py`, so all of them come back in our normal error format. The tests never call the real API, they replace the HTTP session with a fake (`tests/test_papers_service.py`).

Every failed call to OpenAlex (not a 404, that's a normal answer) is also logged as a warning with the path, so you can see in the Cloud Run logs what happened when users got a 502/504. The params are not logged, they contain the API key. OpenAlex also tells us in the `x-ratelimit-remaining-usd` header how much of today's budget is left, and when it's under $0.05 we log `OpenAlex budget almost used up`, before OpenAlex starts answering 429.

```bash
gcloud run services logs read api --region europe-west2 --limit 50 | grep -i -e "external api" -e openalex
```

## Security

- Passwords are hashed with **Argon2id**. We only store the hash, never the password itself.
- Login gives the same error for a wrong email and a wrong password, so you can't use it to find out who has an account.
- Register is limited to 5 requests per minute and login to 10 per IP.
- The web page never puts data from the API into HTML (titles come from OpenAlex, notes from users), and it's served with a Content-Security-Policy that only allows our own scripts. See [Web page](#web-page).
- Normal users can only see or change their own account. Admins can manage everyone.
- There are two database users:
  - `app_owner` owns the tables and is only used to run migrations
  - `app_rw` is what the API uses. It can only select/insert/update/delete rows, so even if someone breaks into the API they can't drop the tables.
- Cloud SQL has no authorized networks. The only way to connect is the Cloud SQL connector, which checks IAM.
- GitHub Actions logs in to Google Cloud with Workload Identity Federation, so there is no service account key stored anywhere. Only the `main` branch of this repo is allowed to deploy.

## Deployment

| When | What runs |
|---|---|
| Pull request | `ci.yml`: lint, tests, migration check, docker build |
| Push to `main` | `deploy.yml`: CI, build and push the image, run migrations, deploy to Cloud Run, check `/health` |

Until Google Cloud is set up, the deploy step is just skipped, so the pipeline stays green.

### Setting up Google Cloud (only once)

You need the `gcloud` CLI, `cloud-sql-proxy`, `psql` and `gh`:

```bash
brew install --cask gcloud-cli
brew install cloud-sql-proxy libpq gh
brew link --force libpq   # puts psql on the PATH
```

1. Create a project on Google Cloud, link billing (or the education credits) and **set a budget alert** (Billing > Budgets & alerts). Cloud SQL costs money even when nobody is using it.
2. Log in and run the setup script:

   ```bash
   gcloud auth login
   PROJECT_ID=<project-id> GITHUB_REPO=dgokduman/group6-mini-project OPENALEX_API_KEY=<key> ./scripts/gcp-setup.sh
   ```

   The script creates everything we need (Cloud SQL, secrets, service accounts, Artifact Registry, Workload Identity Federation), sets up the database roles and adds the variables to the GitHub repo. The OpenAlex key is free from https://openalex.org/settings/api, it's only needed the first time. Running it again is fine, it skips whatever already exists.
3. Push to `main`, or go to Actions > Deploy > Run workflow. The URL of the service shows up in the "Smoke test" step.

### First admin on the deployed version

Register through the API, then connect through the proxy:

```bash
cloud-sql-proxy --gcloud-auth --address 127.0.0.1 --port 5433 <project-id>:europe-west2:g6-db &
psql "host=127.0.0.1 port=5433 user=app_rw dbname=app sslmode=disable" \
  -c "UPDATE users SET role = 'admin' WHERE email = 'you@example.com';"
```

The password for `app_rw` is inside the `database-url` secret.

### Cost

Cloud Run scales down to zero, so the main cost is the Cloud SQL instance (around $10/month for `db-f1-micro`). When the project is graded we should delete the instance (it has deletion protection on, so that has to be turned off first) or just delete the whole project.

## Team

| GitHub | What they built |
|---|---|
| [dgokduman](https://github.com/dgokduman) | Google Cloud setup and CI/CD, register/login with password hashing, the database tables and access rules, the paper search endpoints |
| [bilgili20](https://github.com/bilgili20) | OpenAlex client and paper cache, account settings (`PATCH /me`, `/users/public`), admin features, demo data, the web page |
| [Melisaakdemir](https://github.com/Melisaakdemir) | Favorites endpoints (save, list, edit, delete, other people's favorites) and their access checks |

## How we work

- Nobody pushes directly to `main`. Open a branch (`feature/...`, `fix/...`), make a PR, wait for CI to pass and get one approval.
- New endpoints should come with tests.
- Tasks are tracked in GitHub Issues.

### Adding a new resource

1. Model in `app/models/`, and import it in `app/models/__init__.py`
2. Schemas in `app/schemas/`
3. Endpoints in `app/resources/`, and add the blueprint to `BLUEPRINTS` in `app/resources/__init__.py`
4. `flask --app wsgi db migrate -m "add <name>"`, then check the generated file
5. Tests in `tests/`
