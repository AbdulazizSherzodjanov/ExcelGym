# ExcelGym

ExcelGym is a practice-first Excel learning platform. The project includes the Django foundation, responsive landing page and auth, course and lesson learning paths, and **Phase 3** interactive spreadsheet practice.

## Requirements

- Python 3.11+
- Django 5.2

The local development database is SQLite. PostgreSQL is selected when `DATABASE_URL` is set to a PostgreSQL URL.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Visit http://127.0.0.1:8000. Browse courses at `/learn/`, practice at `/practice/`, and register at `/register/`. The practice progress page is at `/practice/progress/`. Use `/admin/` after creating a staff account with `python manage.py createsuperuser`.

Load or refresh the initial English curriculum with:

```powershell
python manage.py seed_curriculum
```

The command is safe to run more than once. It creates four learning paths and 30 lessons. Beginner lessons and the first three intermediate lessons are free; remaining lessons require an active backend subscription entitlement.

Load or refresh the initial spreadsheet exercises with:

```powershell
python manage.py seed_exercises
```

This creates 10 published exercises with editable datasets. The first five are free with up to five submitted attempts per exercise. Pro exercises use the existing server-side subscription entitlement check.

## Spreadsheet formula support

The custom spreadsheet module is intentionally isolated in `static/js/spreadsheet.js`, with a matching server-side parser in `core/formula_engine.py`. Supported functions are `SUM`, `AVERAGE`, `MIN`, `MAX`, `COUNT`, `COUNTIF`, `SUMIF`, `IF`, `VLOOKUP` (exact match), and `XLOOKUP` (exact match). It also supports basic `+`, `-`, `*`, `/`, comparisons, A1 references, `$` absolute-reference markers, and ranges for supported functions. It rejects unknown functions, external references, and formulas outside its size/range limits. It does not use `eval`.

Univer was evaluated for this phase. Its open-source repository is Apache 2.0 licensed, and its current docs show a browser CDN route without a build step. The documented CDN setup depends on React UMD and many version-matched scripts; Univer recommends package-manager/build-tool integration for a modern production setup. This app keeps its no-React/no-npm constraint with the modular vanilla-JavaScript editor and restricted formula parser instead. The editor requires a modern browser with JavaScript enabled. The CDN setup documented by Univer also requires internet access. See the [Univer CDN guide](https://docs.univer.ai/guides/sheets/getting-started/installation/cdn), [installation guidance](https://docs.univer.ai/guides/sheets/getting-started/installation), and [Apache 2.0 license](https://github.com/dream-num/univer/blob/dev/LICENSE).

Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, and `DJANGO_ALLOWED_HOSTS` in the deployment environment. Set `DATABASE_URL` to a PostgreSQL URL for production. Never commit production secrets.

## Free access

ExcelGym is completely free. All published lessons, exercises, career paths, simulations, challenges, and progress tools are available without a subscription. Historical subscription records remain in the database for compatibility, but checkout and payment processing are disabled.

## Structure

- `config/` — Django settings, URL configuration and WSGI/ASGI entry points
- `core/` — learning and exercise models, access checks, formula parser, validation, admin, and seed commands
- `templates/` — shared layout, account, learning, exercise catalogue, and workspace pages
- `static/js/` — spreadsheet grid and formula interpreter
- `static/css/site.css` — responsive ExcelGym design system
