using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;

namespace SocialTemplate.Endpoints;

public static class MessagesEndpoints
{
    public static void MapMessages(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/messages");

        // GET /api/messages/{userId} — переписка с пользователем
        g.MapGet("/{userId:int}", async (int userId, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var msgs = await db.Messages
                .Where(m => (m.SenderId == me.Id && m.RecipientId == userId) ||
                            (m.SenderId == userId && m.RecipientId == me.Id))
                .OrderBy(m => m.CreatedAt)
                .Select(m => new
                {
                    m.Id,
                    m.Content,
                    m.CreatedAt,
                    m.SenderId,
                    m.RecipientId,
                    Outgoing = m.SenderId == me.Id
                })
                .ToListAsync();

            // помечаем входящие сообщения прочитанными
            var incoming = await db.Messages
                .Where(m => m.SenderId == userId && m.RecipientId == me.Id && !m.IsRead)
                .ToListAsync();
            foreach (var m in incoming) m.IsRead = true;
            await db.SaveChangesAsync();

            return Results.Ok(msgs);
        });

        // POST /api/messages — отправить личное сообщение
        g.MapPost("", async (SendMessageDto dto, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();
            if (dto.RecipientId == me.Id) return Results.BadRequest(new { error = "Нельзя писать самому себе" });

            var recipient = await db.Users.FindAsync(dto.RecipientId);
            if (recipient is null) return Results.NotFound(new { error = "Получатель не найден" });

            var msg = new Message
            {
                SenderId = me.Id,
                RecipientId = dto.RecipientId,
                Content = dto.Content
            };
            db.Messages.Add(msg);
            await db.SaveChangesAsync();
            return Results.Ok(new { msg.Id, msg.CreatedAt });
        });

        // GET /api/messages — список диалогов (последнее сообщение с каждым собеседником)
        g.MapGet("", async (HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var all = await db.Messages
                .Where(m => m.SenderId == me.Id || m.RecipientId == me.Id)
                .OrderByDescending(m => m.CreatedAt)
                .Select(m => new { m.Id, m.SenderId, m.RecipientId, m.Content, m.CreatedAt })
                .ToListAsync();

            var convos = new Dictionary<int, object>();
            foreach (var m in all)
            {
                var otherId = m.SenderId == me.Id ? m.RecipientId : m.SenderId;
                if (!convos.ContainsKey(otherId))
                    convos[otherId] = new { otherId, m.Content, m.CreatedAt };
            }
            return Results.Ok(convos.Values);
        });
    }

    public record SendMessageDto(int RecipientId, string Content);
}
