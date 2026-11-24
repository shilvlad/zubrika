# Контент и импорт CSV

Первый предмет история, разработка на проверенном наборе 7 класса, затем покрытие 5–11. Единая российская школьная программа: точную редакцию и распределение по классам необходимо проверить по официальным источникам. ChatGPT готовит CSV в ходе совместной разработки; источники — официальные программы, академические справочники, музеи, архивы. Не копировать большие фрагменты учебников. Каждая опубликованная запись имеет проверяемый источник, черновики проверяются. Целевой ориентир 2100 единиц знаний, не критерий приёмки до согласования наполнения.

Единый каталог data/history/: manifest.json (schema_version), curriculum.csv, topics.csv, topic_grades.csv, events.csv, terms.csv, persons.csv, phenomena.csv, periods.csv, documents.csv, organizations.csv, item_grades.csv, item_topics.csv, item_relations.csv, sources.csv, item_sources.csv, flashcards.csv, questions.csv. Не дублировать записи по классам.

Предварительные заголовки CSV:
```csv
# events.csv
external_id,title,year,description,difficulty,status
# terms.csv
external_id,title,definition,difficulty,status
# item_grades.csv
external_id,curriculum_code,grade
# item_topics.csv
external_id,topic_code
# item_sources.csv
external_id,source_external_id,locator
# flashcards.csv
external_id,knowledge_external_id,front,back,status
# questions.csv
external_id,knowledge_external_id,question,option_1,option_2,option_3,option_4,correct_option,status
```
Остальные поля и схемы файлов уточнить до первой загрузки. UTF-8, корректное CSV-экранирование, стабильные external_id, годы целые без 0. Порядок: справочники и программы, источники, темы, материалы, привязки, связи, источники материалов, ручные карточки/вопросы, проверка/публикация. CLI сначала: validate, dry-run, upsert. Идемпотентность, транзакции, проверка ссылок/дубликатов, номера строк и поля ошибок, аудит, сохранение внутренних ID и прогресса, отсутствие строки не удаляет данные. Смысловые изменения маркируются отдельно. Веб-админ использует тот же импортёр, без дублирования логики. JSON — возможное расширение. CSV с реальными учебными материалами ещё не подготовлены.

## Реализованный контракт v1 (приоритет над предварительными заголовками выше)

manifest.json: {"schema_version":1,"subject":"history","language":"ru","change_reason":"Описание редакции"}.
Файлы UTF-8, необязательные, точные заголовки:

```csv
# curriculum.csv
code,version,name,source_url,status
# topics.csv
code,parent_code,name,description,sort_order,status
# topic_grades.csv
topic_code,curriculum_code,curriculum_version,grade
# sources.csv
external_id,title,author,publisher,url,publication_year,source_type,license
# events.csv
external_id,title,year,description,difficulty,status
# terms.csv
external_id,title,definition,difficulty,status
# items.csv
external_id,type,title,description,difficulty,status
# item_grades.csv
external_id,curriculum_code,curriculum_version,grade
# item_topics.csv
external_id,topic_code
# item_sources.csv
external_id,source_external_id,locator
```

items.csv: person, phenomenon, period, document, organization, cause_consequence, geography; события и термины — отдельные файлы. Год события может быть пустым, но не нулём. Сложность 1–5. Коды стабильные ASCII lowercase; учебная программа идентифицируется кодом и версией. Статусы материалов draft/published/archived; программ draft/active/archived. Источник и привязки к теме и классу обязательны при публикации. Ссылки добавляются или обновляются; отсутствие строки не удаляет записи. Любое изменение формулировки, описания или года консервативно считается смысловым; изменение сложности/статуса/связей — редакционным. Публикация и изменение опубликованного материала требуют --allow-publish. Проверка фактической достоверности источника — отдельная редакторская процедура, не HTTP-проверка.

Запуск из корня репозитория с работающим локальным Compose (папка data/history доступна контейнеру):

```bash
docker compose run --rm --no-deps -v "$PWD/data/history:/data:ro" backend python -m app.modules.content.import_csv validate /data --allow-publish
docker compose run --rm --no-deps -v "$PWD/data/history:/data:ro" backend python -m app.modules.content.import_csv dry-run /data --allow-publish
docker compose run --rm --no-deps -v "$PWD/data/history:/data:ro" backend python -m app.modules.content.import_csv upsert /data --allow-publish
```

validate и dry-run выполняют транзакционные проверки БД с rollback; upsert фиксирует только целиком успешный импорт. Отчёт в stdout JSON, ошибка в stderr, код 1. Сейчас остановка на первой ошибке; отдельный журнал import_jobs, удаление/замена связей, ручные карточки, вопросы и отношения между материалами — будущие этапы. CI использует только синтетические данные в одноразовой БД; реальные учебные материалы не загружаются автоматически.
