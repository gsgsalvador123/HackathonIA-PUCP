# RanchaAlerta · atajos (en Windows: usar iniciar.ps1 o los comandos equivalentes)
PY ?= .venv/bin/python

setup:            ## entorno local: dependencias, .env y panel
	python -m venv .venv && $(PY) -m pip install -r requirements.txt
	$(PY) scripts/setup_env.py
	cd app/web && npm ci && npm run build

demo:             ## semilla + corrida con el episodio guardado (no necesita internet)
	$(PY) scripts/seed.py

up:               ## API (8000) y panel (3000) en local
	$(PY) -m uvicorn api.main:app --app-dir app --port 8000 & cd app/web && npx next start -p 3000

test:             ## pruebas del producto y consistencia con el modelo de Kaggle
	$(PY) -m pytest app/tests -q && $(PY) app/test_consistencia.py

prod:             ## producción con Docker (ver docs/DESPLIEGUE.md)
	docker compose up -d --build
