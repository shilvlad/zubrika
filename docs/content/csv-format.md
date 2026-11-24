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
