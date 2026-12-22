# PROJECT_STATUS.md — Zubrika

Срез: 22.12.2026 · main `8700b78a1dce4acbc520fd1284e5e09a498a6016`. Документация [PR #69](https://github.com/shilvlad/zubrika/pull/69) ещё не влита; этот следующий PR основан на её ветке.

## Цель
Образовательная платформа 5–11 классов: заучивание, тренировка, контрольная. История, русский язык, математика, география, физика. [Документация](docs/README.md).

## Текущее состояние
- [#66](https://github.com/shilvlad/zubrika/pull/66), [#67](https://github.com/shilvlad/zubrika/pull/67): расширение ФОП и редакторских материалов. [#68](https://github.com/shilvlad/zubrika/pull/68): 850 заданий 7 класса с транзакционным импортом.
- [Инвентаризация 22.12](docs/content/federal-curriculum/catalog-inventory-2026-12-22.md): 2659 CSV draft, 3 archived; 132 senior editorial и 682 ФОП draft отдельно, 60 черновиков открытой практики. 47 треков. Это не число опубликованных материалов в БД и не процент покрытия.
- Проверены ID и варианты всех 850 упражнений (521 математика, 329 русский); независимый расчёт 521 математического ответа без расхождений. В текущем PR 13 редакторских уточнений с сохранением ID и вариантов. Новые CI-проверки ещё не подтверждены.
- Main [CI/DEV](https://github.com/shilvlad/zubrika/actions/runs/50998163320) и [security](https://github.com/shilvlad/zubrika/actions/runs/50998163377) success; deploy job success. [PROD promotion](https://github.com/shilvlad/zubrika/actions/runs/50999729592) и [DEV history import](https://github.com/shilvlad/zubrika/actions/runs/50999729524) skipped.
- [CI PR #69](https://github.com/shilvlad/zubrika/actions/runs/51024085529) и [security](https://github.com/shilvlad/zubrika/actions/runs/51024085349) success; deploy skipped.

## Следующий шаг
1. Согласовать merge #69 (он может запустить DEV-поставку), затем перенести базу текущего PR на main и проверить CI перед merge.
2. Подтвердить реальный состав каталога на DEV/PROD read-only: предмет, класс, уровень, статусы и ручные вопросы; не выводить числа из зелёного deploy.
3. После разрешения владельца — штатный Grade 7 subject import в DEV, контроль трёх учебных режимов, ID/прогресса; PROD только после проверки и согласования. [Справочник CI/CD](docs/operations/workflows.md).
4. Продолжить сверку материалов с атомарными требованиями ФОП и независимую педагогическую приёмку. Перед MVP проверить мобильную админку, безопасность, восстановление, уведомления и приватность.

Прямой доступ к БД/серверам не использовался. Новая поставка и импорты не выполнялись.
