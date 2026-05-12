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

В составе Docker Compose также поднимается MinIO для будущего хранения изображений инвентаря:

```text
API:     http://127.0.0.1:9000/
Console: http://127.0.0.1:9001/
Bucket:  ski-rental-media
```

Логин и пароль для локальной разработки задаются в `.env`:

```env
MINIO_ROOT_USER=ski_rental_minio
MINIO_ROOT_PASSWORD=ski_rental_minio_password
MINIO_STORAGE_ENABLED=True
MINIO_ENDPOINT_URL=http://minio:9000
MINIO_PUBLIC_ENDPOINT_URL=http://127.0.0.1:9000
MINIO_ACCESS_KEY=ski_rental_minio
MINIO_SECRET_KEY=ski_rental_minio_password
MINIO_BUCKET_NAME=ski-rental-media
```

Сервис `minio-init` автоматически создает bucket и включает публичное чтение файлов из bucket для локальной разработки.
В Docker Compose Django обращается к MinIO по внутреннему адресу `http://minio:9000`, а браузер получает ссылки на изображения через `http://127.0.0.1:9000`.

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

Открыть с телефона в той же Wi-Fi сети:

```text
https://172.20.10.3:8443/
```

Для QR-сканера на телефоне нужен HTTPS, потому что мобильный браузер дает доступ к камере только в защищенном контексте. При первом открытии браузер может предупредить о самоподписанном сертификате. Для локальной разработки нужно принять предупреждение или установить dev-сертификат как доверенный на телефоне.

Текущий dev-сертификат содержит IP `172.20.10.3` и `192.168.1.4`. Если IP Mac изменился на другой, добавьте новый IP в `ALLOWED_HOSTS` внутри `.env` и пересоздайте dev-сертификат для нового IP.

Посмотреть состояние контейнеров:

```bash
docker compose ps
```

Посмотреть логи Django:

```bash
docker compose logs -f web
```

Посмотреть логи MinIO:

```bash
docker compose logs -f minio
```

Перенести старые локальные изображения инвентаря из `media/inventory/` в MinIO:

```bash
docker compose run --rm -v "$PWD/media:/app/media:ro" web python manage.py migrate_inventory_images_to_storage --dry-run
docker compose run --rm -v "$PWD/media:/app/media:ro" web python manage.py migrate_inventory_images_to_storage
```

Команда переносит только старые ссылки вида `/media/...`, заполняет новое поле `image` и не удаляет локальные файлы.

Остановить контейнеры:

```bash
docker compose down
```

Остановить контейнеры и удалить Docker-базу данных:

```bash
docker compose down -v
```

Команда `down -v` удаляет volume `postgres_data`, поэтому все данные PostgreSQL из Docker-окружения будут потеряны.
Она также удаляет volume `minio_data`, поэтому файлы MinIO из Docker-окружения будут потеряны.
