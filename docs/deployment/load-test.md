# Нагрузочная проверка MVP

GitHub Actions: Isolated MVP load test. Отдельный runner, Compose project zubrika-load, одноразовая БД, актуальные материалы 7 класса и стартовые пакеты 5/6/8/9, синтетические аккаунты, без SMTP. URL строго localhost. В конце удаляются только volumes этого проекта.

Ступени: 5/120 с, 20/300 с, 50/600 с, 100/600 с. Автоматические запуски на push и PR отключены; только ручной workflow_dispatch. Авторизация с плавным стартом, профиль, каталог, выдача карточек, контрольная 10 вопросов, статистика. Отчёт p95/max/count/error по ручкам, snapshots ресурсов до и после. Цели p95 500 мс, начало контрольной и login 2 с, ноль ошибок. Не считать результаты GitHub runner сайзингом VPS; повторить на выделенном тестовом хосте с целевыми ресурсами и дополнить FSRS write, мониторингом CPU/RAM/DB и edge rate limits. Данные DEV и PROD не затрагиваются.

09.12 (historical snapshot): isolated stack imported the then-current 1045-item catalogue (grade 7 and starters 5/6/8/9); workload additionally writes FSRS ratings and reads grade 8 mathematics. Targets unchanged. Runner timings are not capacity evidence for the 2-vCPU VPS. Manual 50-user run deferred until after MVP; not a release gate.
