# Публикация учебного пакета в DEV

Актуальный workflow: **DEV history content import**. Старый DEV grade 7 content acceptance удалён. Автоматический импорт возможен после успешного Content CI на main при DEV_CONTENT_AUTO_IMPORT=true; ручной запуск принимает content_run и полный content_sha успешного main push Content CI или Full CI с пакетом editorial-acceptance. Для SHA требуется успешный Repository security checks.

Только закрытый DEV, не PROD. Проверяется воспроизводимость артефакта, совместимость backend и текущий main. Сначала резервное копирование, затем транзакционный импорт и снятие старых привязок тем к 7 классу. Старые записи и пользовательские данные не удаляются. При неожиданной программе или несовпадении видимого каталога транзакция откатывается. Историческая приёмка отдельно.

См. [справочник workflow](../../operations/workflows.md).
