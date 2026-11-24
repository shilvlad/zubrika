# Архитектура и стек

Monolith First, Microservices Ready. Python 3.14 (проверить совместимость; 3.13 при необходимости), FastAPI, Uvicorn, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, Authlib (проверить VK ID), uv, pytest, Ruff, mypy. Vue 3, TypeScript, Vite, Vue Router, Pinia, PrimeVue, Tailwind CSS, Vitest, ESLint, Prettier, Playwright. REST JSON /api/v1/, OpenAPI и генерация TS-клиента. Docker Compose, Nginx, GitHub Actions + Ansible, приватный GHCR, выделенный Ubuntu 24.04 LTS VPS. DEV первым с автоматическим деплоем main; PROD после приёмки только вручную. См. [CI/CD и развёртывание](../operations/deployment.md).

```mermaid
flowchart TD
 B[Браузер] --> N[Nginx / TLS для публичного доступа]
 N --> F[Vue SPA]
 N --> A[FastAPI]
 A --> I[Identity / Users]
 A --> C[Content]
 A --> L[Learning]
 A --> Q[Assessment]
 A --> M[Management / Import]
 A --> S[Analytics]
 I --> P[(PostgreSQL)]
 C --> P
 L --> P
 Q --> P
 M --> P
 S --> P
 I --> O[Google / VK ID / SMTP]
```

Модули владеют данными, взаимодействуют через публичные интерфейсы и DTO, не импортируют чужие ORM-модели. Внутренние вызовы без HTTP; позже заменяем адаптерами. Минимизировать междоменные транзакции, хранить критичное состояние вне процесса. События с надёжной доставкой для критичных изменений (outbox, идемпотентность). Не вводить брокеры, Redis, Kubernetes, Keycloak, service mesh без необходимости. В будущем извлекать сервисы постепенно, отдельные БД и gateway/BFF сохраняют API frontend. Миграция данных и транзакций потребует работ.

Monorepo: backend/app/modules/{identity,users,content,learning,assessment,analytics,management,importer}, backend/tests, backend/migrations, frontend/src/modules по функциональным областям, frontend/src/shared, data/history, docs, deploy, .github/workflows. Имена каталогов ориентировочные; код ещё не создан.
