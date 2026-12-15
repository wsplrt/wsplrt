using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;
using SocialTemplate.Endpoints;

var builder = WebApplication.CreateBuilder(args);

// ── База данных: локальный PostgreSQL через Npgsql ──
// Строка подключения берётся из appsettings.json → ConnectionStrings:SocialDb
builder.Services.AddDbContext<AppDbContext>(opt =>
    opt.UseNpgsql(builder.Configuration.GetConnectionString("SocialDb")));

builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

var app = builder.Build();

// Создаём БД и таблицы при первом запуске.
// Для продакшена эту часть лучше заменить на миграции:
//   dotnet ef migrations add Init && dotnet ef database update
using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
    db.Database.EnsureCreated();
}

if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

// ── Раздача статики (HTML/CSS/JS из папки wwwroot) ──
app.UseDefaultFiles();
app.UseStaticFiles();

// ── API эндпоинты ──
app.MapAuth();        // /api/auth     — регистрация, вход, выход, профиль
app.MapPosts();       // /api/posts    — лента, посты, лайки, репосты
app.MapFriends();     // /api/friends  — поиск, заявки, список друзей
app.MapMessages();    // /api/messages — личные чаты

// SPA fallback: любой не-API путь отдаёт index.html
app.MapFallbackToFile("index.html");

app.Run();
