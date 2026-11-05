# KnowledgeTest

Персональная многопользовательская платформа для тематического самотестирования.

## Требования

- Linux
- Docker Engine
- Docker Compose plugin (`docker compose`)
- Git (необязательно)

## Быстрый запуск

1. Распакуйте архив и перейдите в каталог проекта.
2. Создайте конфигурацию окружения:

   ```bash
   cp .env.example .env
   ```

3. Измените `SECRET_KEY` и `POSTGRES_PASSWORD` в `.env`.
4. Соберите и запустите приложение:

   ```bash
   docker compose up --build -d
   ```

5. Создайте администратора:

   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

6. Откройте:
   - Приложение: http://localhost:8000/
   - Админка: http://localhost:8000/admin/

Остановка: `docker compose down`

Остановка с удалением базы данных: `docker compose down -v` (ОСТОРОЖНО: удалит данные).

## Создание пользователей

Самостоятельная регистрация не предусмотрена. Администратор создаёт пользователей в Django Admin:
`/admin/` → «Пользователи» → «Добавить пользователя».

## Структура каталога

Направление → Предмет → Раздел → Вопросы.

Вопрос относится к разделу. Тип ответа:
- `single` — один правильный вариант;
- `multiple` — несколько правильных вариантов.

## Полезные команды

```bash
docker compose logs -f web
docker compose exec web python manage.py makemigrations
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
```

## Важно перед публикацией в интернете

Текущая конфигурация предназначена для локальной разработки. Перед публичным запуском:
- `DEBUG=0`;
- установить уникальные `SECRET_KEY` и пароли;
- настроить `ALLOWED_HOSTS`;
- использовать HTTPS и production-сервер (например, Gunicorn);
- настроить резервное копирование PostgreSQL и media;
- не публиковать порт PostgreSQL наружу.
