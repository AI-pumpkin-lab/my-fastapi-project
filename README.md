# Два микросервиса на FastAPI

ToDo хранит список задач, Short URL создаёт короткие ссылки. Каждый сервис использует свою базу SQLite и создаёт таблицу при старте.

| Сервис | Swagger UI | База данных |
| --- | --- | --- |
| ToDo | <http://localhost:8000/docs> | `data/todo.sqlite3` |
| Short URL | <http://localhost:8001/docs> | `data/shorturl.sqlite3` |

## Локальный запуск без Docker

Нужен Python 3.12. Из корня репозитория установите зависимости.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r todo_app/requirements.txt -r shorturl_app/requirements.txt
```

Запустите ToDo из корня репозитория.

```bash
source .venv/bin/activate
python -m uvicorn todo_app.main:app --port 8000
```

В другом терминале из того же каталога запустите Short URL.

```bash
source .venv/bin/activate
python -m uvicorn shorturl_app.main:app --port 8001
```

Для другого расположения баз укажите путь к каталогу в переменной окружения `DATA_DIR`.

## Сборка и запуск через Docker

Команды выполняются из корня репозитория. При запуске контейнеров именованные тома монтируются в `/app/data`.

```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/

docker volume create todo_data
docker volume create shorturl_data

docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```

## Проверка API

### ToDo

| Метод и путь | Действие | Успешный ответ |
| --- | --- | --- |
| `POST /items` | Создать задачу | `201` |
| `GET /items` | Получить список задач | `200` |
| `GET /items/{item_id}` | Получить задачу | `200` |
| `PUT /items/{item_id}` | Заменить поля задачи | `200` |
| `DELETE /items/{item_id}` | Удалить задачу | `204` |

Укажите вместо `1` значение `id` из ответа на POST. При обновлении передайте `title`. Если опустить `description` или `completed`, они получат значения `null` и `false` соответственно.

```bash
curl -fsS -X POST http://localhost:8000/items \
  -H 'Content-Type: application/json' -d '{"title":"Проверить сервис","description":"Дымовой тест"}'
curl -fsS http://localhost:8000/items
curl -fsS http://localhost:8000/items/1
curl -fsS -X PUT http://localhost:8000/items/1 \
  -H 'Content-Type: application/json' -d '{"title":"Проверить сервис","completed":true}'
```

### Short URL

| Метод и путь | Действие | Успешный ответ |
| --- | --- | --- |
| `POST /shorten` | Создать короткую ссылку для HTTP(S) URL | `201` |
| `GET /{short_id}` | Перенаправить на исходный URL | `307` |
| `GET /stats/{short_id}` | Вернуть `short_id` и `full_url` в JSON | `200` |

Подставьте `short_id` из ответа на POST. У запроса на короткую ссылку проверьте статус `307` и заголовок `Location`.

```bash
curl -fsS -X POST http://localhost:8001/shorten \
  -H 'Content-Type: application/json' -d '{"url":"https://example.com/articles/fastapi"}'
SHORT_ID='подставьте_short_id'
curl -si "http://localhost:8001/$SHORT_ID"
curl -fsS "http://localhost:8001/stats/$SHORT_ID"
```

Запрос к неизвестному ID возвращает `404`. Некорректное тело запроса возвращает `422`.

### Сохранение после перезапуска

После создания задачи и короткой ссылки перезапустите контейнеры. Повторите `GET /items` и `GET /stats/{short_id}` с тем же идентификатором. В обоих ответах должны быть сохранённые записи.

```bash
docker restart todo-service shorturl-service
curl -fsS http://localhost:8000/items
curl -fsS "http://localhost:8001/stats/$SHORT_ID"
# Удаление задачи после проверки. Замените 1 на её ID.
curl -si -X DELETE http://localhost:8000/items/1
```

## Повторяемая проверка

Запустите из корня репозитория:

```bash
bash scripts/check-docker.sh
```

Скрипт собирает образы, запускает сервисы на портах 8000 и 8001 и повторно создаёт контейнеры с теми же именованными томами. Он проверяет CRUD, документацию, редирект, статистику ссылки и сохранность записей. Временные контейнеры и тома удаляются после прогона, собранные образы остаются локально. Освободите порты 8000 и 8001 перед запуском. Для обычного Docker Engine укажите `DOCKER_TEST_CONTEXT=default`.

При локальной проверке через Uvicorn оба сервиса ответили на `/docs`, все операции ToDo прошли, а короткая ссылка вернула `307` и исходный URL в заголовке `Location`. После перезапуска процессов обе записи сохранились в файлах SQLite.

## Публикация на Docker Hub

Подставьте свой логин Docker Hub, затем пометьте и отправьте собранные образы.

```bash
DOCKERHUB_USER='ваш_логин'
docker login
docker tag todo-service:latest "$DOCKERHUB_USER/todo-service:latest"
docker tag shorturl-service:latest "$DOCKERHUB_USER/shorturl-service:latest"
docker push "$DOCKERHUB_USER/todo-service:latest"
docker push "$DOCKERHUB_USER/shorturl-service:latest"
```

Для запуска опубликованных образов передайте их полные имена вместо локальных тегов в командах `docker run` выше.
