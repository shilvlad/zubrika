# Логическая модель данных v0.1

PostgreSQL, UUID для бизнес-сущностей, UTC TIMESTAMPTZ, snake_case, Alembic. FK внутри доменов; логические междоменные ссылки с проверкой целостности через контракты. JSONB только с типизированной валидацией. Ниже логическая спецификация, не готовый DDL. PK обычно id UUID; таблицы связей — составной PK. Обязательные и nullable поля, CHECK и индексы уточняются при миграциях.

## identity
- accounts: id, email (нормализованный unique, временно nullable при OAuth), email_verified_at, status (pending/active/blocked/deleted), created_at, updated_at, last_login_at, deleted_at.
- password_credentials: account_id PK, password_hash, password_changed_at.
- external_identities: id, account_id, provider, provider_subject, provider_email (nullable), linked_at, last_used_at; unique(provider, provider_subject).
- sessions: account_id, хеш идентификатора, сроки, отзыв; one_time_tokens: account_id, тип, хеш, срок, использование; roles, account_roles.

## users
- profiles: account_id PK, display_name, current_grade SMALLINT 5–11, created_at, updated_at.
- settings: account_id PK, locale, timezone, theme, daily_review_limit (nullable), updated_at. Класс — рекомендация, не ограничение доступа.

## content
- subjects: id, code unique, name, description, status, sort_order.
- grades: id SMALLINT PK, name, is_active.
- curricula: id, code, name, version, source_url, status; одна активная программа MVP; уникальность code/version при хранении редакций.
- topics: id, subject_id, parent_id nullable, code, name, description, sort_order, status, created_at, updated_at; уникальный код в предмете, запрет циклов и родителя другого предмета.
- topic_curricula: topic_id, curriculum_id, grade_id.
- knowledge_types: id, code unique, name; типы материала из ТЗ.
- knowledge_items: id, external_id unique, subject_id, type_id, title, description, attributes JSONB, difficulty SMALLINT, language_code, status draft/published/archived, revision, semantic_revision, created_at, updated_at, published_at.
- knowledge_item_topics: knowledge_item_id, topic_id.
- knowledge_item_grades: knowledge_item_id, curriculum_id, grade_id.
- knowledge_item_relations: id, source_item_id, target_item_id, relation_type (caused_by/resulted_in/participant/part_of/related_to/preceded_by/followed_by).
- sources: id, external_id unique, title, author, publisher, url, publication_year, source_type, license, accessed_at.
- knowledge_item_sources: knowledge_item_id, source_id, locator.
- knowledge_item_revisions: id, knowledge_item_id, revision, semantic_revision, snapshot JSONB, change_type, change_reason, changed_by, created_at; unique(item, revision).
- flashcard_templates: id, code unique, knowledge_type_id, front_template, back_template, required_attributes JSONB, status, version. Декларативный синтаксис без выполнения кода.
- flashcards: id, external_id unique, knowledge_item_id, template_id nullable, generation_type automatic/manual, front/back (для ручных обязательны), explanation, status, created_at, updated_at. Автокарточки со стабильными ID, текст по актуальной версии; исключать неоднозначность.
- question_templates: id, code unique, knowledge_type_id, generator_code, configuration JSONB, version, status.
- manual_questions: id, external_id unique, knowledge_item_id, question_text, explanation, difficulty, status, revision, created_at, updated_at.
- manual_question_options: id, question_id, answer_text, is_correct, sort_order; при публикации ровно 4 уникальных, 1 верный.

Исторический год — целое в attributes.year: 1380 н. э., -44 до н. э., 0 запрещён; нет месяца/дня/диапазона в MVP. Для недатируемых одним годом материалов текстовое описание, исключение из годовых генераторов. Индекс по году для поиска. Каждая опубликованная единица имеет источник. revision растёт при любой правке, semantic_revision — только при изменении смысла; старые результаты сохраняются, новый смысл требует переучивания. Правки опубликованного контента и шаблонов должны сохранять воспроизводимость истории и исключать выдачу непроверенного черновика. Способ атомарной публикации редакций уточнить в реализации.

## learning
- user_knowledge_progress: id, user_id, knowledge_item_id, learned_semantic_revision, state, scheduler_code, scheduler_version, scheduler_state JSONB, first_review_at, last_review_at, next_review_at, review_count, lapse_count, needs_relearn, updated_at; UNIQUE(user_id, knowledge_item_id).
- review_history: id, user_id, knowledge_item_id, flashcard_id, semantic_revision, session_id nullable, rating, reviewed_at, duration_ms, scheduler_code/version, scheduler_state_before/after JSONB, next_review_at; хранить также параметры планировщика или ссылку на неизменяемую конфигурацию и idempotency key.
- study_sessions: id, user_id, subject_id/grade_id/topic_id nullable, mode (standard/daily_review/favorites/difficult_items), started_at, finished_at, status.
- favorites: user_id, knowledge_item_id, created_at.
- review_signals: id, user_id, knowledge_item_id, signal_type, source_event_id, priority, created_at, resolved_at; идемпотентность по событию и материалу.

Прогресс общий для всех карточек и классов. История конкретных карточек сохраняется. Запись истории и изменение состояния атомарны; параллельные/повторные запросы не удваивают повторение. Ошибки тестов — отдельные сигналы, не поддельные оценки FSRS.

## assessment
- sessions: id, user_id, subject_id, grade_id, topic_id nullable, mode training/exam, status in_progress/completed/abandoned, question_limit (10/null), started_at, finished_at, answered_count, correct_count, score_percent, grade, grading_policy_snapshot JSONB.
- session_questions: id, session_id, knowledge_item_id, knowledge_revision, semantic_revision, template_id/version nullable, manual_question_id nullable, position, question_text, question_type, explanation, content_snapshot JSONB, created_at; UNIQUE(session_id,position).
- session_question_options: id, session_question_id, answer_text, position, is_correct.
- answers: id, session_question_id unique, selected_option_id, is_correct, answered_at, duration_ms. Вариант обязан принадлежать данному вопросу; серверная проверка; оценка выставляется атомарно при завершении.

## analytics
На MVP вычисляемые представления или публичные интерфейсы: user_learning_summary, user_subject_progress, user_topic_progress, user_grade_progress, user_exam_statistics, user_training_statistics, user_difficult_items, user_daily_activity. Общие итоги distinct knowledge_item_id, при разрезах возможен учёт в разных группах. Позднее проекции событий.

## management
- import_jobs: id, initiated_by, source_type, file_name, file_checksum, import_type, import_mode, schema_version, status, total_rows, inserted_rows, updated_rows, skipped_rows, failed_rows, started_at, finished_at.
- import_errors: id, import_job_id, row_number, external_id, field_name, error_code, error_message, created_at.
- content_reports: id, user_id, knowledge_item_id, flashcard_id/session_question_id nullable, message, status, resolution, resolved_by, created_at, resolved_at.
- audit_log: id, actor_id, action, entity_type, entity_id, changes JSONB, created_at. Без секретов.

## ER (логические связи)
```mermaid
erDiagram
 ACCOUNTS ||--|| PROFILES : has
 ACCOUNTS ||--o{ EXTERNAL_IDENTITIES : links
 ACCOUNTS ||--o| PASSWORD_CREDENTIALS : has
 SUBJECTS ||--o{ TOPICS : contains
 TOPICS o|--o{ TOPICS : parent
 SUBJECTS ||--o{ KNOWLEDGE_ITEMS : contains
 KNOWLEDGE_TYPES ||--o{ KNOWLEDGE_ITEMS : classifies
 KNOWLEDGE_ITEMS ||--o{ ITEM_TOPICS : maps
 TOPICS ||--o{ ITEM_TOPICS : maps
 KNOWLEDGE_ITEMS ||--o{ ITEM_GRADES : maps
 GRADES ||--o{ ITEM_GRADES : maps
 CURRICULA ||--o{ ITEM_GRADES : maps
 KNOWLEDGE_ITEMS ||--o{ ITEM_SOURCES : cites
 SOURCES ||--o{ ITEM_SOURCES : supports
 KNOWLEDGE_ITEMS ||--o{ ITEM_REVISIONS : versions
 KNOWLEDGE_ITEMS ||--o{ FLASHCARDS : presents
 KNOWLEDGE_ITEMS ||--o{ MANUAL_QUESTIONS : tests
 MANUAL_QUESTIONS ||--|{ MANUAL_OPTIONS : contains
 ACCOUNTS ||--o{ KNOWLEDGE_PROGRESS : learns
 KNOWLEDGE_ITEMS ||--o{ KNOWLEDGE_PROGRESS : tracks
 ACCOUNTS ||--o{ REVIEW_HISTORY : reviews
 FLASHCARDS ||--o{ REVIEW_HISTORY : presents
 ACCOUNTS ||--o{ FAVORITES : selects
 KNOWLEDGE_ITEMS ||--o{ FAVORITES : selected
 ACCOUNTS ||--o{ ASSESSMENT_SESSIONS : starts
 ASSESSMENT_SESSIONS ||--o{ SESSION_QUESTIONS : contains
 SESSION_QUESTIONS ||--|{ QUESTION_OPTIONS : offers
 SESSION_QUESTIONS ||--o| ANSWERS : receives
 ACCOUNTS ||--o{ REVIEW_SIGNALS : receives
 IMPORT_JOBS ||--o{ IMPORT_ERRORS : reports
```

## Индексы и события
Индексы: email, provider/subject, topics(subject,parent), item external_id, subject/type/status, year, обратные индексы item_topics и item_grades, progress(user,next_review_at), review_history(user,item,reviewed_at), sessions(user,started_at), session_questions(session,position), нерешённые signals(user,priority), audit(entity_type,entity_id,created_at). Доменные события UserRegistered, UserDeleted, KnowledgeItemPublished/MeaningChanged/Archived, ReviewCompleted, TrainingAnswerIncorrect, ExamCompleted, ContentImported. Надёжная доставка критичных событий, outbox и идемпотентные потребители. Не вводить партиционирование или реплики без нагрузки.

## Реализация справочников (0003_catalog)
Таблицы subjects, grades, curricula, topics, topic_curricula. Семь классов и предмет «История» — единственные начальные данные. Учебная программа и темы не выдумываются: добавляются после проверки официальной редакции и подготовки CSV. Уникальная активная программа, составной FK родителя в том же предмете, защита от самоссылки и циклов statement-trigger; запись дерева сериализуется advisory lock в READ COMMITTED. API /api/v1/catalog/{subjects,grades,topics?subject=history&grade=7} требует пользовательской сессии, возвращает опубликованные темы активной программы и опубликованных предков; классы независимы от профиля. Плоский список с parent_id позволяет произвольную глубину. Администрирование, импорт и knowledge_items следующим срезом. Проверка циклов обходом дерева на каждую изменяющую операцию рассчитана на небольшой каталог MVP; массовый импорт должен использовать пакетные операции.
