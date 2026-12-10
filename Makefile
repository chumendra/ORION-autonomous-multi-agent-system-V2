.PHONY: dev test test-backend test-frontend lint clean

dev:
	@echo "Start backend: cd backend && uvicorn app.main:app --reload --port 8000"
	@echo "Start frontend: cd frontend && npm run dev"

test: test-backend test-frontend

test-backend:
	cd backend && pytest -q --cov=app --cov-report=term-missing

test-frontend:
	cd frontend && npm test -- --run

lint:
	cd backend && ruff check app tests
	cd frontend && npx tsc --noEmit

clean:
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/.coverage frontend/.next artifacts
