using Microsoft.AspNetCore.Http;
using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;
using SocialTemplate.Models;

namespace SocialTemplate.Endpoints;

// Хелпер: достаёт текущего пользователя из Bearer-токена в заголовке Authorization.
// Возвращает null, если токена нет/он невалиден — вызывающий отвечает 401.
public static class AuthExtensions
{
    public static async Task<User?> GetCurrentUserAsync(this HttpContext ctx, AppDbContext db)
    {
        if (!ctx.Request.Headers.TryGetValue("Authorization", out var auth) ||
            !auth.ToString().StartsWith("Bearer "))
            return null;

        var token = auth.ToString()["Bearer ".Length..].Trim();
        var session = await db.Sessions
            .Include(s => s.User)
            .FirstOrDefaultAsync(s => s.Token == token && s.ExpiresAt > DateTime.UtcNow);

        return session?.User;
    }
}
