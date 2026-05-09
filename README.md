# Ski Rental

Информационная система для управления пунктом проката горнолыжного оборудования.

## Запуск через Docker

Перед первым запуском нужен локальный файл `.env`. Создайте его на основе шаблона:

```bash
cp .env.example .env
```

Проверьте, что `SECRET_KEY` в `.env` обернут в одинарные кавычки, если внутри значения есть символ `$`.

Собрать и запустить приложение вместе с PostgreSQL:

```bash
docker compose up -d --build
```

Применить миграции:

```bash
docker compose exec web python manage.py migrate
```

Создать администратора:

```bash
docker compose exec web python manage.py createsuperuser
```

Открыть приложение:

```text
http://127.0.0.1:8000/
```

Посмотреть состояние контейнеров:

```bash
docker compose ps
```

Посмотреть логи Django:

```bash
docker compose logs -f web
```

Остановить контейнеры:

```bash
docker compose down
```

Остановить контейнеры и удалить Docker-базу данных:

```bash
docker compose down -v
```

Команда `down -v` удаляет volume `postgres_data`, поэтому все данные PostgreSQL из Docker-окружения будут потеряны.
