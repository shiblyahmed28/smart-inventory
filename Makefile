.PHONY: up down migrate run front test lint shell seed demo

up:
	docker compose up -d
	@echo "Waiting for postgres to accept connections..."
	@until docker compose exec -T postgres pg_isready -U sims -d sims >/dev/null 2>&1; do sleep 1; done

down:
	docker compose down

migrate:
	cd backend && . .venv/bin/activate && python manage.py migrate

run:
	cd backend && . .venv/bin/activate && python manage.py runserver

front:
	cd frontend && npm run dev

# pytest exits 5 for "no tests collected" — harmless, tolerated for a clean checkout.
test:
	cd backend && . .venv/bin/activate && pytest; ret=$$?; [ $$ret -eq 0 ] || [ $$ret -eq 5 ]

lint:
	cd backend && . .venv/bin/activate && ruff check .

shell:
	cd backend && . .venv/bin/activate && python manage.py shell

seed:
	cd backend && . .venv/bin/activate && python manage.py seed_demo

demo: up migrate seed
