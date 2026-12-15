using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;
using SocialTemplate.Models;

namespace SocialTemplate.Endpoints;

public static class FriendsEndpoints
{
    public static void MapFriends(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/friends");

        // GET /api/friends/search?q= — поиск пользователей для добавления в друзья
        g.MapGet("/search", async (string? q, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var users = await db.Users
                .Where(u => u.Id != me.Id && (q == null || u.Username.Contains(q)))
                .Take(20)
                .Select(u => new { u.Id, u.Username, u.Email })
                .ToListAsync();

            return Results.Ok(users);
        });

        // POST /api/friends/request — отправить заявку в друзья (по userId ИЛИ username)
        g.MapPost("/request", async (FriendRequestDto dto, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var friend = await db.Users.FirstOrDefaultAsync(u =>
                (dto.UserId != null && u.Id == dto.UserId) ||
                (dto.Username != null && u.Username == dto.Username));
            if (friend is null) return Results.NotFound(new { error = "Пользователь не найден" });
            if (friend.Id == me.Id) return Results.BadRequest(new { error = "Нельзя добавить себя" });

            var exists = await db.Friendships.AnyAsync(f =>
                (f.RequesterId == me.Id && f.AddresseeId == friend.Id) ||
                (f.RequesterId == friend.Id && f.AddresseeId == me.Id));
            if (exists) return Results.BadRequest(new { error = "Уже есть связь или заявка" });

            db.Friendships.Add(new Friendship
            {
                RequesterId = me.Id,
                AddresseeId = friend.Id,
                Status = FriendshipStatus.Pending
            });
            await db.SaveChangesAsync();
            return Results.Ok(new { ok = true });
        });

        // GET /api/friends/requests — входящие заявки ко мне
        g.MapGet("/requests", async (HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var reqs = await db.Friendships
                .Where(f => f.AddresseeId == me.Id && f.Status == FriendshipStatus.Pending)
                .Select(f => new { f.Id, Requester = new { f.Requester!.Id, f.Requester.Username } })
                .ToListAsync();

            return Results.Ok(reqs);
        });

        // POST /api/friends/accept — принять заявку (стать друзьями)
        g.MapPost("/accept", async (AcceptDto dto, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var fr = await db.Friendships.FirstOrDefaultAsync(f =>
                f.Id == dto.FriendshipId && f.AddresseeId == me.Id);
            if (fr is null) return Results.NotFound();

            fr.Status = FriendshipStatus.Accepted;
            await db.SaveChangesAsync();
            return Results.Ok(new { ok = true });
        });

        // GET /api/friends — список друзей
        g.MapGet("", async (HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var friendIds = await db.Friendships
                .Where(f => f.Status == FriendshipStatus.Accepted &&
                            (f.RequesterId == me.Id || f.AddresseeId == me.Id))
                .Select(f => f.RequesterId == me.Id ? f.AddresseeId : f.RequesterId)
                .ToListAsync();

            var friends = await db.Users
                .Where(u => friendIds.Contains(u.Id))
                .Select(u => new { u.Id, u.Username, u.Email })
                .ToListAsync();

            return Results.Ok(friends);
        });
    }

    public record FriendRequestDto(int? UserId, string? Username);
    public record AcceptDto(int FriendshipId);
}
