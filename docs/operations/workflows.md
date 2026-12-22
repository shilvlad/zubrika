# GitHub Actions — эксплуатационный справочник Zubrika

Ревизия от 21.12.2026. Список соответствует файлам в `.github/workflows/` после этой ревизии. 19 workflow, из них 17 самостоятельных и 2 вызываемых. Не выбирать workflow по старому названию из истории Actions: сначала сверить таблицу ниже.

## Быстрый выбор

| Ситуация | Что запускать |
|---|---|
| Обычный PR с кодом | Ничего вручную: запускаются CI и Repository security checks. Дождаться CI gate и security. |
| Merge кода в main | CI запускается сам; сборка, публикация в GHCR и DEV-деплой при DEV_AUTO_DEPLOY=true. |
| Нужно выпустить код на DEV вручную | CI / DEV bootstrap and deploy → main → mode=deploy. |
| Нужно только собрать релизные образы | CI → main → mode=build. Без SSH-деплоя. |
| Просто прогнать регрессию без поставки | Full regression (manual) → main. |
| Выпустить проверенный релиз на PROD | PROD manual release promotion → main → release_run, release_sha, mode=deploy, DEPLOY-PROD. |
| Изменили только историю 7 класса | Content CI автоматически; далее DEV history content import (при выключенном автоимпорте — вручную), после проверки и согласования PROD history content import. |
| Изменили географию или физику 7 класса | Full CI, DEV/PROD на текущем SHA, затем Grade 7 subject import отдельно для предмета и окружения. |
| Проверить PROD без пересборки | PROD readiness verification → check (или audit). |
| Проверить возможность восстановления | Isolated PostgreSQL restore verification (синтетические данные) или PROD readiness verification → restore (реальная локальная копия, изолированный контейнер). |

## Полный каталог workflow

Все ручные операции с серверами выполняются с ветки **main**. В GitHub Actions выбрать workflow → Run workflow → main → заполнить параметры. Успех workflow без выполненного целевого job (Skipped) не означает успешный деплой или импорт.

### CI, сборка, тесты

| Workflow (файл) | Триггер/режим | Назначение, результат, когда использовать |
|---|---|---|
| [CI / DEV bootstrap and deploy](../../.github/workflows/ci.yml) | PR; push main; ручной mode=bootstrap/deploy/build (deploy по умолчанию) | Основной оркестратор. Классификация изменений, проверка, GHCR, DEV. bootstrap только для новой/восстанавливаемой инфраструктуры; deploy — существующий DEV; build — только публикация образов и манифеста. |
| [Reusable build, test and publish](../../.github/workflows/build.yml) | workflow_call; publish=true/false | Внутренний Full CI, не запускать напрямую. Один комплект образов проверяется параллельно; при publish=true — Trivy и неизменяемые digest, release-manifest (90 дней), editorial-acceptance (7 дней). |
| [Reusable editorial acceptance](../../.github/workflows/content-check.yml) | workflow_call | Внутренний Content CI: сборка backend, изолированный PostgreSQL, валидация CSV/тем, импорт и стабильность ID. Артефакт editorial-acceptance (7 дней). Не публикует образы, не касается VPS. |
| [Full regression (manual)](../../.github/workflows/nightly.yml) | Только ручной, main, без параметров | Бывший Nightly full regression. Вызывает Full CI с publish=false. Unit/API, миграции, E2E Chromium+iPhone, редакторские и runtime-проверки. Без публикации, SSH и сканирования релизных образов. Плановый ночной запуск удалён. |
| [Repository security checks](../../.github/workflows/security-check.yml) | PR; push main; ручной | Bandit (SAST) и Trivy secret scan. Отдельный security-результат по SHA используется шлюзами импорта/автопоставки. Устаревший PR-run отменяется при новом коммите; main security не отменяется этой оптимизацией. |
| [Isolated PostgreSQL restore verification](../../.github/workflows/restore-check.yml) | PR/push main при изменениях workflow, restore_check.sh или backup.sh; ручной | Сборка одноразового Compose, backup/restore синтетических данных, сравнение таблиц, ID каталога, login. Артефакт restore-report. Не восстанавливает PROD. |
| [Isolated MVP load test](../../.github/workflows/load-mvp.yml) | Только ручной; users=5/20/50/100, seconds=30/120/300/600 | Отдельный localhost-стенд на runner, нагрузка на API и FSRS, отчёт load-results (30 дней). Не release gate, не бенчмарк VPS. Начать с 5 / 120. |

### Выпуск и эксплуатация серверов

| Workflow (файл) | Триггер/вход | Назначение и эффект |
|---|---|---|
| [PROD manual release promotion](../../.github/workflows/prod.yml) | Ручной: release_run, release_sha, mode=deploy/bootstrap, confirmation=DEPLOY-PROD; также workflow_run при PROD_AUTO_DEPLOY=true | Проверяет текущий main SHA, release-manifest и успешную сборку; для auto дополнительно DEV deployment/health и security. Блокирует исправимые CRITICAL уязвимости перед изменением PROD; затем Ansible, миграции, health, HTTPS/VK и www-redirect. Не пересобирает образы. |
| [PROD infrastructure bootstrap only](../../.github/workflows/prod-bootstrap.yml) | Ручной: BOOTSTRAP-PROD | Подготовка отдельного VPS (SSH, Docker, ОС, firewall, каталоги), не разворачивает приложение. Только новый/восстанавливаемый сервер. Не нужен при обычном обновлении. |
| [PROD canonical HTTPS edge only](../../.github/workflows/prod-edge.yml) | Ручной: UPDATE-PROD-EDGE | DNS/TLS/Nginx, канонический HTTPS и 301 www→apex, проверки публичных/защищённых endpoint; без пересборки приложения. Для ремонта edge, не обычного релиза. |
| [PROD readiness verification](../../.github/workflows/prod-readiness.yml) | Каждые 6 часов (cron 17 */6 * * *, UTC); ручной mode=check/audit/restore | check — доступность, ресурсы, свежесть резервной копии; audit — дополнительно firewall/порты/sshd; restore — только с VERIFY-PROD-RESTORE, восстановление последнего dump в отдельный ограниченный контейнер. Не меняет рабочую БД, не отправляет dump в Actions. Расписание оставлено как независимый контроль. |
| [DEV SMTP diagnostics](../../.github/workflows/dev-smtp.yml) | Только ручной; recipient необязательный | DNS, Postfix, очередь, доступность SMTP из backend. Пустой recipient — без отправки письма; указывать только согласованный тестовый адрес. Автозапуск по изменению файлов удалён. |
| [DEV administrator grant](../../.github/workflows/dev-admin.yml) | Ручной: action=grant/revoke, email существующего подтверждённого @example.com | Изменение роли только тестовой УЗ DEV. Не создавать новых пользователей этим workflow. |
| [PROD administration](../../.github/workflows/prod-admin.yml) | Ручной: action=grant/revoke, email, UPDATE-PROD-ADMIN | Изменение роли существующей PROD УЗ (grant — подтверждённая и активная). Только по явному согласованию владельца, не для диагностики. |

### Учебный контент

| Workflow (файл) | Триггер/вход | Назначение и когда использовать |
|---|---|---|
| [DEV history content import](../../.github/workflows/dev-content.yml) | Ручной content_run, content_sha; автоматический workflow_run при DEV_CONTENT_AUTO_IMPORT=true и успешном Content CI | История 7 класса: проверяет успешный main push CI (руками допустим Full CI с successful publish/editorial и build), security, воспроизводит пакет, проверяет совместимость backend, делает backup и транзакционный импорт в работающий DEV. Заменяет прежний DEV grade 7 content acceptance. |
| [PROD history content import](../../.github/workflows/prod-content.yml) | Ручной content_run, content_sha, release_sha, IMPORT-HISTORY-PROD | История 7 класса после приёмки на DEV. Принимает Content CI или Full CI main push с пакетом и успешным security; release_sha — фактический SHA приложения PROD, не обязательно content_sha. Backup, проверка точного релиза/совместимости и транзакционный импорт. |
| [Grade 7 subject import](../../.github/workflows/geography-grade7.yml) | Ручной subject=geography/physics/russian/mathematics, target=dev/prod, release_run, IMPORT-GEOGRAPHY-DEV / IMPORT-GEOGRAPHY-PROD / IMPORT-PHYSICS-DEV / IMPORT-PHYSICS-PROD / IMPORT-RUSSIAN-DEV / IMPORT-RUSSIAN-PROD / IMPORT-MATHEMATICS-DEV / IMPORT-MATHEMATICS-PROD | Изолированная публикация выбранного предмета 7 класса (имя YAML сохранено для совместимости). Требует текущий успешный main push Full CI (publish/editorial, publish/build, CI gate, deploy) и security; целевой сервер должен уже работать на этом SHA. Сначала DEV, потом PROD. Проверить SHA и каталог. Нет подстановки DEV SSH/доменов при пустых PROD значениях. |
| [PROD grade 7 pilot content](../../.github/workflows/prod-grade7-pilot.yml) | Ручной PUBLISH-GRADE7-PILOT | Первоначальное наполнение 7 класса целиком (пять предметов). Backup и импорт стартовых материалов. Оставлен для чистой инсталляции/восстановления каталога; не использовать для обычного точечного обновления. Перед запуском отдельно проверить совместимость версии, одобренность всех материалов и успешный CI. |
| [PROD publish grades 5 6 8 9](../../.github/workflows/prod-grades5-9.yml) | Ручной PUBLISH-GRADES-5-9 | Стартовый пакет 5,6,8,9 классов (358 записей на дату ревизии). Аналогично только начальное наполнение после успешного CI; не универсальный редакторский импорт. |

Оба старых PROD seed-workflow оставлены раздельно: у них разные пакеты и эффект. Они сами не проверяют точный CI run/релиз как новые импортеры. Не запускать повторно на заполненном PROD без проверки, не использовать для публикации новых тем. Следующая задача при росте каталога — универсальная публикация предмета/класса с единым проверяемым манифестом и явной приёмкой.

## Что именно делает Full CI

```text
classify ─┬─ content / editorial (разрешённые изменения CSV/JSON истории)
          ├─ check / ...          (PR, Full CI, publish=false)
          └─ publish / ...        (main, Full CI, publish=true)
                    │
                  images → application ─┐
                         → editorial    ├→ build → CI gate → deploy (DEV, если разрешён)
                         → runtime-policy┘
```

| Job | Проверка | Решение ревизии |
|---|---|---|
| classify | Точный diff, тесты маршрутизации, fail-closed | Оставить: предотвращает ошибочный быстрый маршрут. |
| content / editorial | Быстрый импорт только разрешённого контента истории | Оставить. На PR изменения workflow/scripts дополнительно проверяют fast path — это проверка маршрута, не регулярный дубль. |
| check/publish / images | Сборка/повторное использование проверенных image, export SHA256 и IDs | Оставить. Артефакт общий для трёх параллельных проверок. |
| check/publish / application | Backend unit, DB migrations, API/identity/RBAC/assessments, Playwright Chromium + iPhone | Оставить обязательным. |
| check/publish / editorial | Валидация, импорт истории, replay PROD+география+физика, изоляция, privacy/identity, стартовые пакеты | Оставить обязательным. |
| check/publish / runtime-policy | Ресурсные/security-ограничения контейнеров, проверка backup-архива, рестарт БД, Ansible, shell, alerts, gates | Оставить обязательным. Не заменяет actual restore. |
| check/publish / build | Агрегация результатов; для publish=true сканирование и публикация GHCR и manifest | Сохранён стабильный job name (используется downstream gate); checkout/cleanup без publish удалены. |
| CI gate | Успех выбранного маршрута, защита от неожиданного skip | Оставить обязательным. |
| deploy | Ansible и health/version/schema checks DEV | Не дублировать ручным запуском, если автоматический deploy уже зелёный. |
| security (отдельный workflow) | Bandit и секреты в tracked source | Оставить независимо; отменять только устаревшие PR-runs. |
| gate→import (DEV history), release_gate→promote (PROD) | Проверки run/SHA/manifest перед изменением окружения | Оставить. Блокировка окружения перенесена только на реально исполняющийся import/promote, чтобы skipped workflow_run не занимал очередь. DEV import теперь использует ту же группу, что DEV deploy. |

**Важно:** fast path разрешён только строго ограниченным путям history/grade7. География, другие предметы, миграции, код, compose, скрипты и workflow — Full CI. Документация-only не запускает основные CI/security (paths-ignore). Если в GitHub настроен required status check, проверить правила для docs-only PR.

## Как провести обычный релиз

1. PR → успешные CI gate, Repository security checks → merge.
2. Найти успешный **main push** CI / DEV bootstrap and deploy: job publish / build, CI gate и deploy должны быть success для обычного DEV-релиза. Проверить health/version на DEV. Если автодеплой отключён, можно вручную запустить CI mode=deploy; для новых импортеров, которые требуют именно push, отдельно проверить исходный push-run и его jobs.
3. Для ручного PROD выбрать PROD manual release promotion. release_run — числовой ID успешного main CI с release-manifest; release_sha — полный SHA из этого run, равный текущему main. mode=deploy и confirmation=DEPLOY-PROD. Дополнительно убедиться, что security для SHA зелёный (manual flow сам требует сканирование CRITICAL образов, но отдельный repository security gate принудителен именно в auto flow). Прочитать health/HTTPS, зафиксировать итог.
4. Импорт контента — отдельная операция после выпуска подходящей версии; проверять видимость и количество карточек на целевом окружении. Для PROD latest accepted content и release_sha проверять отдельно.
5. Если manifest истёк (90 дней) либо editorial-acceptance истёк (7 дней), не подставлять произвольный run/SHA. Для релиза собрать текущий main заново. Для истории/географии/физики нужен новый успешный push-run с подходящими условиями: ручной build не заменяет требование event=push. Не обходить gate.

## Управляющие настройки

- DEV_AUTO_DEPLOY=true (и заданный DEV_SERVER_HOST) — автоматическая поставка DEV после успешного main Full CI.
- PROD_AUTO_DEPLOY=true — автоматическая promotion успешного push (только после проверки DEV и security). Если не требуется, false или unset. Название PROD manual release promotion не гарантирует, что автоопция отключена.
- DEV_CONTENT_AUTO_IMPORT=true — автопубликация истории только после Content CI (не после каждого Full CI).
- PROD environment = production, approval rules действуют при настройке. SSH keys/host keys, токены и пароли — только Secrets. DEV/PROD отделены. Не менять settings/flags в рамках данной ревизии.
- Любой skipped workflow_run — нормальный результат, если auto выключен или маршрут не подходит; не считать успешной поставкой. GitHub concurrency не является FIFO: возможна замена pending-run. При нескольких ожидающих операциях отслеживать очередь, запускать последовательно; серверный deploy.lock остаётся дополнительной защитой.
- Ручная регрессия не требует server credentials; не проводить нагрузку или E2E с изменением данных на PROD.

## Результаты ревизии

Проверены все 20 YAML на main до изменений, их триггеры/inputs/job dependencies и выборка последних 30 запусков (21.12.2026). Сохранены обязательные проверки, gates, подтверждения и проверка SSH-ключей. Изменения:

- Убран cron nightly, ручной запуск сохранён и переименован.
- Убран старый dev-grade7-content.yml и неиспользуемый launcher dev_grade7_content.py; ручная публикация через проверенный DEV history content import теперь принимает и Full CI main push. Устранён обход строгого CI/security gate.
- SMTP diagnostics только по требованию; security PR — отмена устаревшего запуска; ненужные checkout/cleanup в non-publish final build исключены.
- Restore check больше не зависит от устаревшего числа 581: сравнивает набор опубликованных external_id из собранного каталога. Триггер расширен на изменение backup.sh.
- Разведены DEV/PROD параметры SSH и домена при географии; отсутствующее PROD значение не заменяется DEV значением.
- Readiness cron, все необходимые изолированные тесты и отдельные операционные workflow сохранены. Смена auto-флагов, удаление PROD seed-сценариев и автоматическое восстановление не входят в эту ревизию.

### Фактические длительности

По последнему успешному nightly [49807525535](https://github.com/shilvlad/zubrika/actions/runs/49807525535) (16.12): 270 с wall-clock, сумма длительностей пяти jobs ~468 с (7,8 runner-min). При ежедневном успешном запуске это порядка 234 runner-min за 30 дней до округления/тарифов. Не является точной экономией средств. [49402848049](https://github.com/shilvlad/zubrika/actions/runs/49402848049) (14.12) — успешный main Full CI+DEV за ~9 мин 43 с, [49402726254](https://github.com/shilvlad/zubrika/actions/runs/49402726254) — PR за ~4 мин 47 с.

### Инцидент с Actions (наблюдение 21.12)

[50763745932](https://github.com/shilvlad/zubrika/actions/runs/50763745932): regression / images = failure за ~2 с, steps пусты, runner_name пустое; остальные jobs skipped. [50836721572](https://github.com/shilvlad/zubrika/actions/runs/50836721572): readiness = failure до фактических шагов. Видно несколько повторений обоих случаев после 16.12. Логи через API недоступны (404). Это не доказательство ошибки приложения или PROD: проверить аннотацию запуска, доступность runner, Actions usage/billing и ограничения аккаунта. Readiness не отключать для сокрытия ошибки. PR с этой ревизией требует подтверждённого CI после восстановления доступа к runner.

## Ссылки

- [Настройка DEV](first-dev-deploy.md) (историческая инструкция первого запуска).
- [PROD promotion](../deployment/production.md).
- [Readiness и restore](../deployment/prod-readiness.md).
- [Нагрузочные тесты](../deployment/load-test.md).
- [UI-тесты](../testing/ui.md).
- [Публикация истории DEV](../content/history-grade7/dev-publication.md).
