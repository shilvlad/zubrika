.PHONY: ui-install ui-up ui-down test-ui test-ui-mobile test-ui-desktop test-ui-smoke test-ui-report test-ui-debug
ui-install:
	cd e2e && npm install --no-audit --no-fund && npx playwright install
ui-up:
	bash deploy/scripts/ui-local.sh up
ui-down:
	bash deploy/scripts/ui-local.sh down
test-ui:
	cd e2e && npx playwright test
test-ui-mobile:
	cd e2e && npx playwright test --project=iphone --project=android --project=ipad
test-ui-desktop:
	cd e2e && npx playwright test --project=desktop-chromium --project=desktop-firefox --project=desktop-webkit
test-ui-smoke:
	cd e2e && npx playwright test --grep @smoke
test-ui-report:
	cd e2e && npx playwright show-report
test-ui-debug:
	cd e2e && npx playwright test --ui

.PHONY: ui-admin
ui-admin:
	bash deploy/scripts/ui-local.sh admin

.PHONY: test-ui-visual ui-visual-baseline ui-visual-report
test-ui-visual:
	cd e2e && npx playwright test -c playwright.visual.config.ts
ui-visual-baseline:
	cd e2e && npx playwright test -c playwright.visual.config.ts --update-snapshots=all
ui-visual-report:
	cd e2e && npx playwright show-report visual-report
