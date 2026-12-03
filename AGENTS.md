# AGENTS.md — сведения для AI-агентов

## Обзор проекта

**KnowledgeTest** — многопользовательская платформа для тематического самотестирования сотрудников. Пользователи проходят тесты по вопросам из иерархического каталога (направление → предмет → раздел), а платформа ведёт статистику, список ошибок и интервальное повторение.

Ключевые особенности продукта:

- Пять режимов тестирования: обучение, тест по теме, случайный тест, работа над ошибками, интервальное повторение.
- Вопросы с одним или несколькими правильными ответами; для multiple choice засчитывается только полное совпадение набора вариантов (`apps/questions/services.py:is_answer_correct`).
- Самостоятельная регистрация отключена: пользователей создаёт администратор через Django Admin (`is_staff` — доступ к отчётам, `is_superuser` — полные права).
- Импорт вопросов из XLSX/CSV (до 5 МБ / 1000 строк, с предварительной проверкой и предпросмотром) и экспорт раздела в XLSX.
- История изменений вопросов на основе JSON-снимков (`QuestionRevision`).

## Технологический стек

- **Python 3.12**, **Django 5.1** (монолит, классический MVT).
- **PostgreSQL 16** в Docker; при отсутствии `POSTGRES_HOST` в `.env` настройки автоматически переключаются на SQLite (`config/settings.py:54-67`) — это позволяет гонять тесты без Docker.
- СУБД-драйвер `psycopg[binary]`, `python-dotenv`, `Pillow` (изображения вопросов), `openpyxl` (импорт/экспорт XLSX), `gunicorn` + `whitenoise` (production).
- Фронтенд: серверные шаблоны Django + **Bootstrap 5.3** (подключён через CDN в `templates/base.html`) и собственный CSS `static/css/app.css`. Без JS-фреймворков и сборщиков.
- Конфигурация окружения — через `.env` (образец `.env.example`), загружается в `config/settings.py` через `python-dotenv`.
- Зависимости фиксируются в `requirements.txt` (без lock-файла, диапазоны версий).

## Запуск, сборка и проверка

Есть два сценария запуска. Основной — **WSL2 + Docker** (Docker Desktop на Windows-хосте, проект лежит в `/mnt/d/Projects/knowledgetest`). Запасной — **venv + SQLite** для машин без Docker (например, CI): без `POSTGRES_HOST` в `.env` settings сами переключаются на SQLite.

```bash
# === Основной сценарий: WSL2 + Docker ===
# Подготовка
cp .env.example .env   # затем поменять SECRET_KEY и POSTGRES_PASSWORD

# Dev: исходники смонтированы в контейнер, runserver с автоперезагрузкой
docker compose up --build -d
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py seed_demo   # демо-данные (пароль demo: Demo12345!)

# Production: миграции + collectstatic + Gunicorn, WhiteNoise для статики
docker compose -f docker-compose.prod.yml up --build -d

# Проверка
docker compose exec web python manage.py check
docker compose exec web python manage.py test

# === Запасной сценарий: venv + SQLite (без Docker) ===
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
# .env не создавать или оставить без POSTGRES_HOST — будет SQLite
python manage.py check
python manage.py test
```

- Приложение: http://localhost:8000/, админка: http://localhost:8000/admin/, health-check: `/health/`.
- `docker compose down -v` удаляет volumes с данными (PostgreSQL и медиа).
- Production-настройки безопасности (HSTS, secure-cookies, SSL-redirect) включаются при `DEBUG=0` и управляются переменными окружения (`SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE` и т.д.) — см. `.env.example` и `config/settings.py:103-112`.
- Медиафайлы в production раздаются только авторизованным пользователям (`config/urls.py:protected_media`); статика — через WhiteNoise с сжатием.

## Структура кода

```
apps/
  accounts/   вход/выход, профиль, смена пароля (стандартные auth-views Django)
  catalog/    модели Direction → Subject → Topic, просмотр каталога, seed_demo
  questions/  Question, AnswerOption, Tag, QuestionRevision (+ services: снимки, проверка ответов)
  testing/    TestSession, TestItem, QuestionAttempt — движок тестирования (services.py, forms.py, helpers.py)
  progress/   UserQuestionProgress — прогресс, ошибки, интервальное повторение, статистика и отчёты
  imports/    ImportJob, парсинг/валидация XLSX/CSV, экспорт раздела (services.py ~450 строк)
config/       settings.py, urls.py, wsgi/asgi
templates/    шаблоны по приложениям + base.html, страницы ошибок 403/404/500
static/css/   app.css (кастомизация поверх Bootstrap)
scripts/      вспомогательные скрипты (smoke.py, parse_xlsx.py, inspect_xlsx.py)
docs/         пользовательская инструкция по импорту, диалоги проектирования
```

URL-маршруты (`config/urls.py`): `admin/`, `accounts/`, `catalog/`, `tests/`, `imports/`, корень — `apps.progress` (дашборд, ошибки, повторение, отчёты).

### Архитектурные соглашения

- **Толстый слой сервисов, тонкие view**: бизнес-логика живёт в `services.py` каждого приложения (создание сессии, сохранение ответов, прогресс, импорт). View только принимают запрос, вызывают сервис и рендерят.
- View — функциональные, с декораторами `@login_required` (пользовательские страницы) и `@staff_member_required` (импорт, отчёты, экспорт). Классовых view нет.
- Изменяющие операции в сервисах обёрнуты в `@transaction.atomic`, конкурентный доступ к сущностям — через `select_for_update()` (см. `apps/testing/services.py`).
- Вопрос и его варианты при ответе фиксируются в JSON-**снимок** (`TestItem.snapshot`, `QuestionAttempt.snapshot`), поэтому правки вопросов не искажают уже пройденные тесты и историю (`QuestionRevision`).
- Прогресс и повторение: интервалы 1/3/7/14 дней, далее удвоение до максимума 90 дней; ошибка сбрасывает серию и назначает повторение через 10 минут (`apps/progress/services.py:REVIEW_INTERVALS`). Вопрос считается «над ошибками», пока `wrong_count > 0` и `correct_streak < 3`.
- В каталоге активность фильтруется каскадно (`is_active` на всех трёх уровнях) — см. `scoped_questions` в `apps/testing/services.py`.
- Русский язык интерфейса: `LANGUAGE_CODE = "ru"`, модели имеют `verbose_name` на русском, имена URL (`name="test_run"` и т.п.) — английские.
- Модели и поля именуются в snake_case, enum-выборы — через `models.TextChoices`, внутренние значения на английском (`single`, `multiple`, `in_progress`), отображение — на русском.
- Каждая модель, участвующая в списках, имеет `Meta.ordering`, `__str__` и, где нужно, индексы/UniqueConstraint.
- Каталог защищён от случайного удаления: `on_delete=models.PROTECT` у справочников (направления/предметы/разделы). Ссылки на вопросы в `TestItem`/`QuestionAttempt` — `SET_NULL` (история тестов хранится в JSON-снимках, поэтому использованные вопросы можно удалять; при удалении ссылка обнуляется), у пользователей — тоже `SET_NULL`.

## Тестирование и проверка стиля

- Тесты — стандартные Django `TestCase` в `tests.py` внутри приложений (`accounts`, `imports`, `progress`, `testing`); вспомогательные фабрики — `apps/testing/helpers.py` (`create_catalog`, `create_question`).
- Запуск: `docker compose exec web python manage.py test` (или локально в venv — settings сами подхватят SQLite при отсутствии `POSTGRES_HOST`).
- `manage.py check` — обязательная быстрая проверка после изменений настроек/моделей.
- **Линтер — Ruff** (конфиг `ruff.toml`, только линтинг без форматтера): `ruff check .` — должен проходить без ошибок. Правила: pycodestyle, pyflakes, isort, pyupgrade, bugbear; E501 отключён.
- **Pre-commit** (`.pre-commit-config.yaml`): ruff + базовые хуки. Установка один раз: `pip install -r requirements-dev.txt && pre-commit install`.
- **CI — GitLab** (`.gitlab-ci.yml`): джобы `lint` (ruff) и `test` (check + test на SQLite). Активируется автоматически при размещении репозитория в GitLab.
- `scripts/smoke.py` — прогон ключевых URL под администратором (требует `SMOKE_ADMIN_PASSWORD` в окружении), запускается как `python scripts/smoke.py` внутри контейнера.
- `scripts/parse_xlsx.py` и `inspect_xlsx.py` — отладка импорта XLSX вне веб-интерфейса.

## Рабочий процесс (git)

- Изменения вносятся через feature-ветки (`feature/...`, `fix/...`), в `main` — через merge request / pull request. Прямые коммиты в `main` не приветствуются.
- Коммиты — на русском или английском, в повелительном наклонении, первой строкой краткая суть (до 72 символов).
- Перед коммитом код должен проходить `ruff check .` (pre-commit делает это автоматически).
- `.env`, `db.sqlite3`, `media/`, `staticfiles/` — в `.gitignore`, коммитить их запрещено.

## Критерий готовности изменения (Definition of Done)

Изменение считается готовым, когда:

1. `python manage.py check` и `python manage.py test` проходят (в Docker или venv — см. сценарии выше).
2. `ruff check .` — без ошибок.
3. Если изменились архитектурные соглашения, формат импорта, команды запуска или структура — обновлены этот файл (`AGENTS.md`) и, при необходимости, `README.md` и документация в `docs/`.

## Безопасность

- Секреты только через `.env` (в git не коммитится); `.env.example` — единственный образец, без реальных значений.
- Импорт XLSX: значения ячеек, начинающиеся с `=`, `+`, `-`, `@`, записываются как литералы (защита от CSV/Excel-инъекций) — `apps/imports/services.py:_append_literal`.
- `SECURE_REDIRECT_EXEMPT = [r"^health/$"]` — health-check доступен по HTTP для docker-healthcheck.
- CSRF: все POST-формы через стандартный `{% csrf_token %}`; `CSRF_TRUSTED_ORIGINS` настраивается в production.
- Загрузка файлов ограничена 5 МБ и только для staff (XLSX/CSV, изображения вопросов).

## Важные ограничения и подводные камни

- Основной способ проверки — Docker (WSL2 / Docker Desktop на Windows-хосте); если Docker недоступен, используйте запасной сценарий venv + SQLite (см. «Запуск, сборка и проверка»).
- Не существует management-команды для выгрузки/регистрации пользователей массово — только `createsuperuser` и Django Admin.
- `seed_demo` создаёт демо-данные с фиксированным паролем — только для локальной проверки, не для production.
- При изменении формата импорта синхронно обновляйте: `TEMPLATE_HEADERS` и валидацию в `apps/imports/services.py`, шаблон-генератор `build_template_workbook`, тесты в `apps/imports/tests.py` и документацию `docs/Инструкция по загрузке тестов.md` + `README.md`.
- Стиль кода контролируется Ruff (см. «Тестирование и проверка стиля»); форматтер намеренно не настроен, чтобы не переформатировать существующий код. Придерживайтесь текущего стиля: двойные кавычки, snake_case, комментарии и docstrings на русском, где они нужны.
- `docs/dialog/*` и `docs/Доступ в локальной сети.md` — личные заметки автора (диалоги проектирования, настройка домашней сети с конкретным IP). Это не руководство для разработки; не опирайтесь на них и не считайте частью документации проекта.
