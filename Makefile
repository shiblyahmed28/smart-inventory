.PHONY: up down build logs ps migrate seed test shell
up:
	docker compose up -d
build:
	docker compose build
up-build:
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f --tail=200
ps:
	docker compose ps
migrate:
	docker compose exec backend python manage.py migrate
seed:
	docker compose exec backend python manage.py seed_demo
test:
	docker compose exec backend python manage.py test
shell:
	docker compose exec backend python manage.py shell
