# Первый запуск DEV

Статус: первый bootstrap и повторный bootstrap успешно проверены на DEV (25.11.2026); пользователь подтвердил работу после reboot и включение DEV_AUTO_DEPLOY=true. Автоматическая поставка первой миграции ожидает проверки. Только DEV, Ubuntu 24.04 LTS amd64, выделенный сервер. Рекомендуемый минимум для этой заглушки: 2 vCPU, 2 ГБ RAM, 20 ГБ SSD; 4 ГБ предпочтительно для дальнейшей разработки. Вход root по SSH с паролем должен быть разрешён провайдером. Порты 22 (или выбранный SSH), 80/tcp доступны; исходящий HTTPS для apt, GHCR, Docker Hub. Не использовать сервер с другими приложениями.

## GitHub Settings → Secrets and variables → Actions

Variables:
- DEV_SERVER_HOST: IPv4 VPS.
- DEV_SERVER_PORT: 22, если стандартный.
- DEV_AUTO_DEPLOY: false до первого успешного bootstrap, затем true.

Secrets:
- DEV_SERVER_ROOT_PASSWORD: первоначальный пароль root.
- DEV_SERVER_SSH_PRIVATE_KEY: отдельный непарольный SSH-ключ деплоя. На Mac: ssh-keygen -t ed25519 -f ~/.ssh/zubrika-dev -C zubrika-dev -N ''. Вставить **всё** содержимое приватного файла, не .pub, только в Secrets.
- DEV_SERVER_SSH_HOST_KEY: доверенный публичный ключ SSH сервера, например содержимое /etc/ssh/ssh_host_ed25519_key.pub, полученное через консоль VPS-провайдера. Формат ssh-ed25519 BASE64 [comment], не fingerprint. Не использовать непроверенный ssh-keyscan.
- DEV_GHCR_READ_TOKEN: опционально, если GITHUB_TOKEN не имеет доступа к приватным packages; минимальные права read:packages, с соответствующим владельцем. При отдельном токене укажите его владельца в Variable DEV_GHCR_USER.

Никаких паролей в чат/репозиторий. GHCR packages должны оставаться private; проверить настройки после первого push.

## Запуск
1. Actions → CI / DEV bootstrap and deploy → Run workflow → main → mode bootstrap.
2. Workflow прогонит тесты и сборку, опубликует два образа, установит Docker/Compose, создаст zubrika-deploy, ключ, firewall, постоянный пароль БД и каталоги, развернёт три контейнера и проверит HTTP.
3. Открыть http://IP/ и http://IP/health. На странице ожидаются Frontend OK, Backend ok, PostgreSQL ok, SHA коммита.
4. Повторить mode bootstrap: при рабочем ключе он выполнится через sudo без root-пароля. Проверить отсутствие сброса данных и секретов. После успешной проверки удалить DEV_SERVER_ROOT_PASSWORD, оставить аварийный доступ через консоль провайдера; отключение парольного root SSH выполняется отдельно после проверки.
5. Установить DEV_AUTO_DEPLOY=true. Следующий push/merge в main автоматически поставит проверенную версию. mode deploy — ручное обновление; mode build — только сборка и публикация.

## Локально
cp .env.example .env
docker compose -f compose.yaml -f compose.local.yaml build
docker compose -f compose.yaml -f compose.local.yaml up -d --wait db
docker compose -f compose.yaml -f compose.local.yaml run --rm --no-deps backend alembic upgrade head
docker compose -f compose.yaml -f compose.local.yaml up -d --wait
curl http://127.0.0.1:8080/health
docker compose -f compose.yaml -f compose.local.yaml down (без -v для сохранения данных).

## Сервер
/opt/zubrika/compose.yaml, config/.env (0600), releases/current.env, previous.env, scripts/, backups/postgresql/. Логи: docker compose --env-file config/.env --env-file releases/current.env logs --tail=100. Не публиковать содержимое config/.env. PostgreSQL и backend не публикуют порты. HTTP на IP — только технический DEV, никаких реальных аккаунтов и паролей. Пользователь деплоя через Docker и sudo root-equivalent; SSH-ключ защищать как root credential.

Backup ежедневно в 03:17 по времени сервера, а также перед изменением ревизии БД; pg_dump -Fc, проверка списка архива, ротация 14 дней. Фактический restore-test, отдельный rollback workflow, строгий vulnerability gate, полные lockfiles, TLS, SMTP и PROD ещё не реализованы. Временный registry login удаляется после поставки. Если smoke-test не прошёл, pipeline не подтверждает релиз; автоматического отката БД/контейнеров пока нет. Ручное восстановление только после проверки совместимости; не удалять volume. Версии базовых образов пока фиксируются тегами, release images — digest. Python 3.13 выбран для первой проверки совместимости; переход на 3.14 отдельным шагом. 

## Подтверждённые проверки
- [Первый bootstrap](https://github.com/shilvlad/zubrika/actions/runs/45496920735): check, publish, deploy успешны.
- [Повторный bootstrap](https://github.com/shilvlad/zubrika/actions/runs/45498847787): ok=21 changed=0 failed=0, вход по ключу, backup PostgreSQL и HTTP успешны. Контейнеры backend/frontend пересозданы, БД продолжала работать.
- После reboot пользователь подтвердил доступность приложения; DEV_AUTO_DEPLOY включён. Удаление root-пароля из Secrets рекомендовано, но не подтверждено.
- Первая миграция `0001_domain_schemas` создаёт семь доменных схем. При отличии фактической ревизии от целевой на существующем сервере выполняется backup, затем `alembic upgrade head` отдельным одноразовым контейнером; ошибка останавливает поставку до обновления приложения. CI проверяет миграцию и повторное применение на чистой БД. Health-check требует ожидаемую ревизию. Бизнес-таблицы и автоматический rollback ещё не реализованы.

## Оптимизированный CI/CD
При обычном push main работает единый этап сборки/проверок/публикации и отдельный deploy. Документационные изменения не запускают конвейер. Повторно используются образы неизменённых компонентов и кеши BuildKit/pip/Trivy. При совпадении ревизий Alembic backup перед миграцией и сама миграция пропускаются; ежедневные копии сохраняются. На чистом VPS режим bootstrap остаётся ручным. Для повторного запуска выбирайте deploy (режим по умолчанию), для нового VPS — bootstrap. Ревизия схемы вычисляется динамически из образа. Изменение только frontend может вызвать перезапуск backend из-за APP_VERSION. Результаты оптимизированного pipeline ещё не проверены.

## Ручное освобождение DEV VPS
Перед удалением установите DEV_AUTO_DEPLOY=false. Не удаляйте сервер с полезными данными, пока внешняя копия PostgreSQL и восстановление не проверены. При создании нового VPS обновите IP, доверенный host key и начальный root password secret, запустите bootstrap, восстановите данные при необходимости, проверьте health и только затем включите DEV_AUTO_DEPLOY=true. Управление через API провайдера и Terraform отложено.

## Локальный тест регистрации
Только вымышленные данные. После локальной сборки и миграций запустить Compose с APP_ENV=local AUTH_LOCAL_ORIGIN=http://127.0.0.1:8080 HTTP_BIND=127.0.0.1 HTTP_PORT=8080 (переменные окружения перед командой docker compose -f compose.yaml -f compose.local.yaml up -d --wait). Открыть строго http://127.0.0.1:8080, зарегистрироваться, подтвердить тестовый код, войти, изменить профиль, выйти. На публичном DEV APP_ENV=dev, AUTH_LOCAL_ORIGIN пустой; UI и API регистрации отключены. Не включать локальный тестовый режим на публичном VPS. SMTP, восстановление, отзыв всех сессий, удаление, RBAC, TLS и rate limits остаются задачами до публичной активации.

## HTTPS DEV
Добавить Variable DEV_DOMAIN=zubrika-dev.iteko.su. DNS A должен указывать на DEV_SERVER_HOST, без посторонних A/AAAA; TCP 80/443 разрешены у провайдера. На main ручной deploy или обычный push проверяет DNS, переносит frontend на loopback 127.0.0.1:18081, устанавливает host nginx и certbot, получает сертификат HTTP-01 webroot, включает redirect и certbot.timer с reload hook. Сертификат получается без контактного email; добавить контакт отдельно при необходимости. После первого включения проверять https://DOMAIN/health, не IP. Сбой выдачи оставляет сервис на loopback и edge 503; исправить DNS/firewall и повторить deploy. Не удалять DEV_DOMAIN на существующем TLS VPS без отдельной процедуры возврата порта 80. Регистрация на DEV доступна только после настройки закрытого HTTPS-доступа, описанного ниже. Продление dry-run и реальный TLS ещё предстоит проверить.

## Закрытый тестовый DEV
GitHub Secret DEV_EDGE_PASSWORD — случайный пароль 24–128 символов A–Z, a–z, 0–9, _ или - (например, сгенерировать локально openssl rand -hex 24). Имя пользователя Basic Auth: dev. Не передавать пароль в чат. При DEV_DOMAIN обязательна проверка секрета до изменения сервера; Ansible устанавливает salted SHA-512 crypt hash в /etc/zubrika-dev.htpasswd (root:www-data 0640), защищает существующий edge до включения backend, затем настраивает TLS и проверяет HTTP 308, 401 без доступа, 200 с доступом и auth/config. Только точные /health и /api/v1/health остаются открыты. Authorization не передаётся backend, edge устанавливает служебный маркер; frontend слушает только loopback. На DEV разрешены тестовые email @example.com, токен подтверждения возвращается в UI, Secure/HttpOnly/SameSite=Strict cookie. Не использовать настоящие данные или повторно используемые пароли. Basic Auth — общий временный барьер, не механизм пользовательского RBAC; браузер может помнить пароль до закрытия окна. Смена пароля через обновление Secret и deploy. Если секрет отсутствует, deploy завершается до изменения VPS. Не удалять DEV_DOMAIN на TLS VPS. До публичной регистрации нужны реальная доставка email, восстановление, rate limit уровня приложения, RBAC, политика данных и тестирование безопасности. Продление TLS dry-run остаётся отдельной проверкой.
