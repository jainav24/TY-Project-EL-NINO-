.PHONY: dev-api dev-web test lint refresh-oni dev-emulators

dev-api:
	uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

dev-web:
	cd frontend && npm run dev

dev-emulators:
	firebase emulators:start --only auth,firestore

refresh-oni:
	python -c "import urllib.request; urllib.request.urlretrieve('https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt', 'data/raw/oni.txt'); print('ONI cache refreshed successfully.')"

test:
	pytest backend/tests

lint:
	ruff check .
