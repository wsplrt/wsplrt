using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;
using SocialTemplate.Models;
using SocialTemplate.Services;

namespace SocialTemplate.Endpoints;

public static class AuthEndpoints
{
    public static void MapAuth(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/auth");

        // POST /api/auth/register
        // Регистрация. Почта записывается в БД, но НЕ подтверждается —
        // никакого кода по email мы не шлём и не запрашиваем.
        g.MapPost("/register", async (RegisterDto dto, AppDbContext db) =>
        {
            if (string.IsNullOrWhiteSpace(dto.Username) || string.IsNullOrWhiteSpace(dto.Password))
                return Results.BadRequest(new { error = "Логин и пароль обязательны" });

            if (await db.Users.AnyAsync(u => u.Username == dto.Username))
                return Results.BadRequest(new { error = "Такой логин уже занят" });

            // почта опциональна: если указана — должна быть уникальной (но без подтверждения)
            if (dto.Email != null && await db.Users.AnyAsync(u => u.Email == dto.Email))
                return Results.BadRequest(new { error = "Эта почта уже используется" });

            AuthService.CreateHash(dto.Password, out var hash, out var salt);
            var user = new User
            {
                Username = dto.Username,
                Email = dto.Email,      // почта просто сохраняется (может быть null)
                PasswordHash = hash,
                Salt = salt
            };
            db.Users.Add(user);
            await db.SaveChangesAsync();

            var token = await CreateSession(db, user.Id);
            return Results.Ok(new { token, user = ToPublic(user) });
        });

        // POST /api/auth/login
        g.MapPost("/login", async (LoginDto dto, AppDbContext db) =>
        {
            var user = await db.Users.FirstOrDefaultAsync(u => u.Username == dto.Username);
            if (user is null || !AuthService.Verify(dto.Password, user.PasswordHash, user.Salt))
                return Results.Unauthorized();

            var token = await CreateSession(db, user.Id);
            return Results.Ok(new { token, user = ToPublic(user) });
        });

        // GET /api/auth/me — кто я по токену
        g.MapGet("/me", async (HttpContext ctx, AppDbContext db) =>
        {
            var user = await ctx.GetCurrentUserAsync(db);
            return user is null ? Results.Unauthorized() : Results.Ok(ToPublic(user));
        });

        // POST /api/auth/logout — удаляем текущую сессию
        g.MapPost("/logout", async (HttpContext ctx, AppDbContext db) =>
        {
            var auth = ctx.Request.Headers["Authorization"].ToString();
            if (auth.StartsWith("Bearer "))
            {
                var token = auth["Bearer ".Length..].Trim();
                var s = await db.Sessions.FirstOrDefaultAsync(x => x.Token == token);
                if (s is not null) { db.Sessions.Remove(s); await db.SaveChangesAsync(); }
            }
            return Results.Ok(new { ok = true });
        });
    }

    static async Task<string> CreateSession(AppDbContext db, int userId)
    {
        var token = AuthService.NewToken();
        db.Sessions.Add(new Session
        {
            UserId = userId,
            Token = token,
            ExpiresAt = DateTime.UtcNow.AddDays(30)
        });
        await db.SaveChangesAsync();
        return token;
    }

    static object ToPublic(User u) => new { u.Id, u.Username, u.Email, u.CreatedAt };

    public record RegisterDto(string Username, string? Email, string Password);
    public record LoginDto(string Username, string Password);
}
