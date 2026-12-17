# ARRISE Workspace

An independent team project and backlog management application built with Django 5.2, PostgreSQL, Gunicorn and Nginx. English UI with an original deep-purple, lavender and mint visual system; using the existing ARRISE logo from the internal Referrals repository.

## Features
- Dashboard: active projects, pending tasks, blocked/overdue tasks and estimated monthly ROI.
- Projects: grouped by status, multiple leads, timeline, progress, impact area, stakeholders and monthly/annual estimated ROI.
- Tasks: searchable backlog, list and Kanban-style board, priority, assignee, due date, linked project and status transitions.
- Ops log: team notes and decisions.
- Authentication and Django administration. All authenticated users are trusted members of one shared team and can edit shared records. Staff accounts manage users through admin. No public registration, SSO, per-project permissions, audit trail or real-time collaborative editing.
- Archive or cancel records through status instead of permanent deletion in the workspace.

## Ubuntu deployment (Docker Engine and Compose v2 required)
Run on a server with Git repository access. This starts a **loopback-only** service and does not expose a database port.
```bash
mkdir -p ~/apps
cd ~/apps
git clone https://github.com/oscararrise/notion_arrise.git
cd notion_arrise
umask 077
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s/replace-with-random-secret/$(openssl rand -hex 48)/;s/replace-with-random-password/$(openssl rand -hex 32)/" .env
fi
docker compose up -d --build
docker compose exec web python manage.py check
docker compose exec web python manage.py createsuperuser
docker compose ps
curl -I http://127.0.0.1:8085/login/
```
For a private demo, from your workstation use SSH local forwarding:
```bash
ssh -N -L 8085:127.0.0.1:8085 ubuntu@YOUR_SERVER
```
Open http://localhost:8085. Create individual team users at /admin/. Do not share administrator credentials.

For company rollout, configure an approved HTTPS reverse proxy to 127.0.0.1:8085, overwrite X-Forwarded-Proto with https, set DJANGO_ALLOWED_HOSTS to the approved hostname, DJANGO_CSRF_TRUSTED_ORIGINS to its https origin, DJANGO_HTTPS=1 and recreate web. Restrict access through approved VPN or identity gateway. Review corporate security, data retention and backup requirements before loading real data. The GitHub repository is public; do not commit internal data or credentials. Prefer a private repository for internal development.

## Updates
```bash
cd ~/apps/notion_arrise
git pull --ff-only origin main
docker compose up -d --build
docker compose exec web python manage.py check
docker compose ps
```
Back up before updates: `docker compose exec -T db pg_dump -U workspace -d workspace > workspace-backup.sql` (protect backup permissions and store securely). Never run compose down -v unless intending to delete database data.

## Local development
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1
python manage.py migrate
python manage.py createsuperuser
python manage.py test
python manage.py runserver
```
SQLite is for local development; Compose uses PostgreSQL.

## Demo users
Run `python manage.py seed_demo_users` in the configured environment to create Oscar, Steff and Esteban as non-staff users. Each new user gets a unique random password printed once. Existing accounts (including any administrator) are left untouched. Share passwords privately and use fictional data until corporate access controls are approved.

## Project portfolio and private import
The portfolio supports inline editing, group selection and bulk status updates, direct creation by status, active/my/impact/board views and sorting. The impact view stores source-reported monthly hours and ROI independently (it does not overwrite supplied figures with estimates).

Import private project data from a UTF-8 TSV file outside the repository. Header:
`Project, Description, Status, Lead, Impact area, Start date, Estimated completed date, Decommission date, Units run per month, Minutes saved per run, Monthly hours saved, Monthly ROI (EUR)` (tab-separated, dates d/Mon/yy).

```bash
python manage.py import_projects /private/path/projects.tsv
python manage.py import_projects /private/path/projects.tsv --apply
```

The first command validates and rolls back; the second saves new projects and skips existing titles. Missing lead accounts are inactive placeholders without usable passwords. Invalid target dates are preserved in descriptions for review. Do not commit the export to GitHub.

## Advanced Projects workspace

The project portfolio now includes an ARRISE-branded interactive grid, six built-in views, custom views (personal or shared), persistent personal column settings, multi-condition filters and multi-column sorting. Projects remain shared among authenticated team members; only saved-view configuration ownership and personal preferences are private. No new role is required. Staff administration continues to use Django's existing permissions.

Open the project title's arrow for project documentation, blocks, tasks, file attachments, comments and field history. Attachments are served only after authentication; the current storage cap is 1.5 MB per file. For image/file blocks, enter the attachment ID shown in the project file list. For table blocks, paste tab-separated rows. Mentions use @username. Formulas support numeric property keys and arithmetic only (e.g. units_per_month * minutes_per_run / 60); custom numeric fields use p_ID. Right-click a grid cell to paste TSV (up to 500 supported cells in one transaction). Exports include CSV and XLSX. Workflow rules trigger on a change to the configured status and can notify leads or set progress; historical source ROI values are not automatically recomputed.

Limitations: the documentation editor uses typed blocks with plain text rather than a full rich-text collaborative editor. There is optimistic concurrency for grid edits, not live multi-user cursors or synchronized text editing. Existing Django admin and direct database writes do not participate in the app-level history. Notifications are in-app, not email. User preferences are personal even when a view is shared; only a view owner can change its shared definition. Custom-property archive retains values. The grid fetches projects in batches of 250 and filters the loaded portfolio client-side; very large portfolios require later server-side filtering/virtualization. Keep internal data out of the public repository.

### Safe upgrade on Ubuntu
From the existing checkout, first check for local changes. Run a database backup before migration. The following builds the new image and runs the tests in an isolated SQLite database before restarting the running services:
```bash
cd ~/apps/notion_arrise
git status --short
umask 077
mkdir -p ~/backups/notion_arrise
backup="$HOME/backups/notion_arrise/workspace-$(date +%Y%m%d-%H%M%S).dump"
docker compose exec -T db pg_dump -U workspace -d workspace -Fc > "$backup" && test -s "$backup"
git pull --ff-only origin main
docker compose build web
docker compose run --rm --no-deps -e POSTGRES_HOST= -e DJANGO_DEBUG=1 web python manage.py test
docker compose up -d
docker compose exec web python manage.py check
docker compose exec web python manage.py showmigrations work
docker compose ps
```
The migrations are additive (004 advanced workspace, 005 task parent). Keep the original backup private. Do not run down -v or delete the PostgreSQL volume. If tests fail, do not proceed with the restart. For a rollback, use the previous code revision and the preserved database backup as appropriate, accounting for any writes made since the backup.
