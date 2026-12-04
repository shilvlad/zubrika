# PROD: ручное продвижение релиза

Не запускать до исторической приёмки, проверки почты и проверки восстановления. NAS отложен.

1. Создать отдельный Ubuntu 24.04 amd64 VPS, DNS A и SPF, PTR, исходящий TCP/25, GitHub environment production с required reviewers и разрешением только main.
2. Variables: PROD_SERVER_HOST, PROD_SERVER_PORT, PROD_DOMAIN. DEV_SERVER_HOST/DEV_DOMAIN должны быть доступны для проверки изоляции.
3. Secrets: PROD_SERVER_SSH_PRIVATE_KEY, PROD_SERVER_SSH_HOST_KEY, PROD_SERVER_ROOT_PASSWORD (bootstrap only), при необходимости PROD_GHCR_READ_TOKEN. Не передавать секреты в чат. SMTP credentials не нужны: Postfix на хосте.
4. Выбрать успешный main CI/CD run с release-manifest (артефакт 90 дней), точный SHA, mode bootstrap или deploy, confirmation DEPLOY-PROD. Образы не пересобираются.
5. Workflow проверяет разделение DEV/PROD, DNS, digest, TLS и auth/config. Локальные ежедневные бэкапы сохраняются 14 дней согласно существующему backup.sh.
6. Учебный пакет не публикуется автоматически: редакторский контент требует отдельного утверждения и импорта. До этого PROD не считается готовым к эксплуатации.
7. Rollback: предыдущие digests хранятся в releases/previous.env. При смене схемы нельзя откатывать код без проверки совместимости и восстановления БД. Проверка восстановления и процедура rollback остаются обязательными перед запуском.

Для ручного отката без изменения схемы: `cd /opt/zubrika && scripts/rollback.sh` под пользователем zubrika-deploy. Скрипт проверяет одинаковую ревизию схемы, создаёт бэкап и применяет предыдущий manifest. При ошибке оставляет candidate для диагностики. Перед эксплуатацией проверить на отдельном тестовом сервере. Для миграций со сменой схемы требуется отдельное восстановление.

## Release acceptance before PROD

- Confirm green main build/deploy and immutable manifest.
- DEV SMTP diagnostic: SPF/PTR/A, private relay, outbound 25; one explicit test recipient and actual inbox confirmation. No DKIM by owner decision. No automatic mail.
- Run isolated load tests at 5, 20, 50 and optionally 100 users; record p95, errors and resource samples. Runner results are not VPS capacity certification.
- Review all HIGH/CRITICAL findings, including unfixed and PostgreSQL/host; fix or explicitly accept residual risk. Confirm auth, access control, privacy and account deletion.
- Restore backup into isolated DB and verify schema, accounts and content; test rollback on test host. Approved history package required.
- Separate PROD VPS with A/SPF/PTR and TCP25; prepare environment production with SSH keys and protected reviewers. Never use DEV IP or deploy without owner approval.


## Operational preflight

PROD deployment requires at least 10 GiB free on root/application/Docker storage; initial sizing assumption, revise after testing. Certificate must be valid at least seven days; certbot timer and reload hook remain configured. Before opening PROD, execute certbot renew --dry-run and verify expiry monitoring. Image cleanup is intentionally not automated: preserve all running images plus both current/previous release digests, inspect docker system df and prune only confirmed unused images in a separate maintenance window. Never prune volumes. Review backup space/retention. Verify SSH key access and emergency console before disabling password authentication. No real PROD provisioned by this change.


## Closed PROD pilot (mandatory until separate public release approval)

Set production environment secret PROD_PILOT_PASSWORD to a random URL-safe string >=20 characters (e.g. openssl rand -hex 24). Username pilot. All HTTPS routes including health and API inherit Basic Auth; HTTP serves ACME only and otherwise redirects or returns 503. Nginx strips Authorization before proxying; normal user login remains cookie-based. Workflow verifies anonymous 401 and authenticated health/auth configuration. Only current successful main SHA may be promoted. No public registration until a separately reviewed change removes this gate. Set PROD_DOMAIN=zubrika.online in production variables; PTR pending. First deployment contains migration seed only, not the unapproved history catalogue. Publish reviewed content separately. Never send credentials over HTTP.

## Canonical www alias
Create DNS CNAME www pointing to the apex domain. Both names must resolve only to PROD IPv4. Run PROD canonical HTTPS edge only with UPDATE-PROD-EDGE. Certificate includes both hostnames; www HTTP and HTTPS redirect 301 preserving path/query. Existing pilot gate remains active. No application deployment.

## Automatic PROD promotion (closed pilot)
Set repository Actions variable PROD_AUTO_DEPLOY=true (unset or false disables automatic promotion). DEV_AUTO_DEPLOY=true and working DEV are mandatory. The existing PROD workflow runs after successful main push CI, validates exact commit, actual DEV deployment/health, matching successful repository security, release manifest and immutable digests, then retains existing backup, migration, Trivy and HTTPS/VK smoke checks. Manual workflow_dispatch remains available; automatic bootstrap is prohibited. Production environment approval rules remain effective. Automatic rollback is not enabled. If security is pending, the gate waits up to 10 minutes and fails closed. Superseded commits are rejected before touching PROD. To trigger after enabling the variable, merge a new change or rerun the successful main push CI; verify actual workflow run. Disabling the variable does not cancel an already-running deployment.

## Public beta edge
PROD no longer requires HTTP Basic Auth; DEV remains private. The trusted proxy header, exact origin/host checks, application session and RBAC remain mandatory. PROD health and auth config are public; private API endpoints must reject anonymous requests. The obsolete PROD pilot password file is removed after reload. Public beta does not imply full load, security or curriculum acceptance.
