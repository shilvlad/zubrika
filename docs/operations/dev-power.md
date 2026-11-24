# Управление питанием DEV — Рег.облако

Ручной workflow .github/workflows/dev-power.yml, main, операции status/start/stop. Не создаёт и не удаляет VPS, не изменяет тариф, IP или диски. Terraform и внешнее резервирование — отдельно. API v1: https://developers.cloudvps.reg.ru/reglets/power_on_off.html. Актуальный биллинг: https://reg.cloud/support/cloud/billing/stoimost-uslug-iaas-v-publichnom-oblake-reg-ru. Старая документация API противоречит актуальному биллингу: экономию после API stop необходимо подтвердить по фактическим списаниям и тарифу.

## Настройка
1. В панели Рег.облака Settings/Настройки получить API token. Он может предоставлять доступ ко всем облачным серверам услуги; не передавать в чат, ограничить доступ к репозиторию. По возможности использовать отдельный проект/токен DEV.
2. GitHub Actions Secret REGCLOUD_API_TOKEN.
3. GitHub Actions Variable REGCLOUD_DEV_SERVER_ID — числовой ID VPS из панели или GET /v1/reglets; не ID услуги. DEV_SERVER_HOST остаётся текущим IPv4. Скрипт требует совпадение обоих идентификаторов. При отсутствии ID текущий CI/CD работает как ранее. После установки ID ошибку API считаем ошибкой поставки, не пытаемся подключаться вслепую.
4. Сначала выполнить status и проверить ID/IP. Затем вручную stop, проверить состояние в панели и фактическую тарификацию; затем start, проверить отдельный CI run и health. Никаких автоматических start/stop по расписанию пока нет.

## Поведение
STOP: проверка состояния и ID/IP, SSH с закреплённым host key, локальный backup под deploy lock, корректный docker compose stop, API stop, ожидание off. Если backup или SSH не прошли, API stop не выполняется. Если API stop не прошёл после остановки контейнеров, сервер может оставаться включённым с остановленным приложением; запустить start и проверить отдельный deploy. Копия остаётся на VPS и не защищает от его удаления.
START: API start (идемпотентно для active), ожидание active, SSH, dispatch обычного CI mode=deploy через GITHUB_TOKEN с actions:write (workflow_dispatch разрешён GitHub). Новый запуск заново проверяет main и переиспользует компонентные образы при наличии; не обещает поставку последнего успешного релиза, если main сломан. Power workflow подтверждает запуск VPS и постановку CI в очередь, а не завершение deploy. Проверить отдельный run. При отказе dispatch запустить обычный deploy вручную.
STATUS: только GET, никаких изменений. Общая concurrency group zubrika-dev-release с CI предотвращает одновременный deploy и power operation; GitHub сохраняет не более одного pending run в группе, не ставить несколько операций подряд.
При push main и выключенном VPS CI/publish сохраняются, шаги deploy пропускаются. Ошибки API, несовпадение IP или неизвестный статус блокируют операции. Автоматический bootstrap, destroy и TTL не включены. Проверки на реальном API ещё не выполнены.
