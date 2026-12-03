# Предварительный аудит перед MVP

Проверено вручную: identity API/service/security, DB engine, RBAC, personal decks, ZIP import, Dockerfile, Nginx edge и deployment workflows. Не полный SAST/DAST/пентест. Исходная точка b7b214c, CI 45888482686.

Исправления: ограничение одновременно выполняемых Argon2 операций (4 на процесс, 64 MiB каждая; перегрузка 503), общий ответ при недоступной почте и дубликате, DB timeout, CSP и Permissions-Policy на edge, блокировка исправимых CRITICAL в PROD по точным digest. Неисправимые CRITICAL и HIGH требуют отдельного review/принятия риска; сканировать также PostgreSQL и хост. Существующий скан выявил HIGH и CRITICAL, включая zlib CVE-2023-45853 с will_not_fix, msgpack и setuptools с доступными исправлениями. Не считать отсутствие исправления доказательством безопасности. Обновление зависимостей и базовых образов — отдельная проверяемая задача.

Остаток: анализ времени ответов enumeration (одинаковый статус не гарантирует одинаковое время), rate limit по аккаунту и распределённым IP, SSH password/root hardening после подтверждения доступа и наличия аварийного канала, проверка CSP в браузере через HTTPS, политика приватности/удаление аккаунта, проверка RBAC/IDOR всех ручек, SMTP реальная доставка и риск без DKIM. Docker group и NOPASSWD root эквивалентны root: ключ деплоя считать привилегированным. PROD не запускать до проверки.


03.12 baseline 47091477513: backend OS 93 HIGH/2 CRITICAL, Python 5 HIGH, frontend 13 HIGH. Fixed-version candidates from scanner: msgpack 1.2.3, urllib3 2.8.0, setuptools >=78.1.1. Apply dependency resolution and pip check, refresh base image namespace, rerun scan; do not claim findings fixed until verified. Separate repository security scan runs Bandit (high/high findings fail) and Trivy secret scan (redact matched values; do not upload raw secret artifacts). Full CVE disposition, PostgreSQL/host scan, account deletion policy, retention and authorization remain open.
