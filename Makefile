.PHONY: install run test lint eval docker

install:
	pip install -r requirements.txt

run:
	uvicorn incident_triage.api:app --host 0.0.0.0 --port 8000

test:
	pytest -q

lint:
	ruff check .

eval:
	python -m eval.run_eval

docker:
	docker compose up --build
