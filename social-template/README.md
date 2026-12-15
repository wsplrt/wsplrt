# Шаблон соцсети (C# + HTML/CSS/JS)

Минималистичный **каркас соцсети**, который можно докрутить под себя.
Реализовано: регистрация (без подтверждения почты), друзья,
личные чаты, лента новостей, лайки и репосты. Данные лежат в локальной PostgreSQL.

## Стек
- **Бэкенд:** ASP.NET Core 8 (Minimal API, C#)
- **БД:** PostgreSQL + Entity Framework Core (провайдер Npgsql)
- **Фронтенд:** чистые HTML / CSS / JS без сборщиков

## Что уже работает
- Регистрация и вход (пароль хешируется PBKDF2, токен сессии хранится в БД)
- Почта сохраняется при регистрации, но **НЕ подтверждается** — код не запрашивается
- Друзья: поиск, заявка, принятие
- Личные чаты (диалоги, отправка, авто-обновление каждые 3 сек)
- Лента новостей (посты друзей + свои)
- Лайки (переключаемые) и репосты

## Как запустить
1. Установи **.NET 8 SDK**: https://dotnet.microsoft.com/download
2. Подними локальный **PostgreSQL** и создай БД, например `social`:
   ```bash
   createdb social
   ```
3. Укажи строку подключения в `appsettings.json` → `ConnectionStrings:SocialDb`
   (по умолчанию:
   `Host=localhost;Port=5432;Database=social;Username=postgres;Password=postgres`)
4. Запусти:
   ```bash
   cd social-template
   dotnet run
   ```
5. Открой `http://localhost:5000` (или порт из вывода).

База и таблицы создаются автоматически при первом запуске (`EnsureCreated`).
Для продакшена замени на миграции:
```bash
dotnet tool install --global dotnet-ef
dotnet ef migrations add Init
dotnet ef database update
```

## Структура
```
social-template/
├─ Program.cs                 настройка DI, статики, подключение эндпоинтов
├─ appsettings.json           строка подключения к PostgreSQL
├─ Models/                    сущности БД (User, Post, Friendship, Like, Message, Session)
├─ Data/AppDbContext.cs       контекст EF + связи между таблицами
├─ Services/AuthService.cs    хеширование паролей и генерация токенов
├─ Endpoints/                 API: auth, posts, friends, messages
└─ wwwroot/                   фронтенд
   ├─ index.html              разметка (экраны входа и основной интерфейс)
   ├─ css/style.css           МИНИМАЛЬНЫЕ стили + подробные комментарии — дописывай сам
   └─ js/app.js               вся клиентская логика
```

## API (кратко)
| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/auth/register` | регистрация `{ username, email, password }` |
| POST | `/api/auth/login` | вход `{ username, password }` |
| GET  | `/api/auth/me` | профиль по токену |
| POST | `/api/auth/logout` | выход |
| GET  | `/api/posts/feed` | лента |
| GET  | `/api/posts/user/{id}` | посты пользователя |
| POST | `/api/posts` | создать пост `{ content }` |
| POST | `/api/posts/{id}/like` | переключить лайк |
| POST | `/api/posts/{id}/repost` | репост |
| GET  | `/api/friends/search?q=` | поиск людей |
| POST | `/api/friends/request` | заявка в друзья `{ userId | username }` |
| GET  | `/api/friends/requests` | входящие заявки |
| POST | `/api/friends/accept` | принять `{ friendshipId }` |
| GET  | `/api/friends` | список друзей |
| GET  | `/api/messages/{userId}` | переписка |
| POST | `/api/messages` | сообщение `{ recipientId, content }` |
| GET  | `/api/messages` | список диалогов |

Все защищённые запросы шлют заголовок: `Authorization: Bearer <token>`
