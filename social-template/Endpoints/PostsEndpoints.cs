using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.EntityFrameworkCore;
using SocialTemplate.Data;
using SocialTemplate.Models;

namespace SocialTemplate.Endpoints;

public static class PostsEndpoints
{
    public static void MapPosts(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/posts");

        // GET /api/posts/feed — лента: посты друзей + свои, сначала новые
        g.MapGet("/feed", async (HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var friendIds = await db.Friendships
                .Where(f => f.Status == FriendshipStatus.Accepted &&
                            (f.RequesterId == me.Id || f.AddresseeId == me.Id))
                .Select(f => f.RequesterId == me.Id ? f.AddresseeId : f.RequesterId)
                .ToListAsync();

            var allowed = friendIds.Append(me.Id).ToList();

            var posts = await db.Posts
                .Where(p => allowed.Contains(p.AuthorId))
                .OrderByDescending(p => p.CreatedAt)
                .Take(100)
                .Select(p => new
                {
                    p.Id,
                    p.Content,
                    p.CreatedAt,
                    Author = new { p.Author!.Id, p.Author.Username },
                    LikesCount = p.Likes.Count,
                    LikedByMe = p.Likes.Any(l => l.UserId == me.Id),
                    Repost = p.RepostOf == null ? null : new
                    {
                        Id = p.RepostOf.Id,
                        Content = p.RepostOf.Content,
                        AuthorId = p.RepostOf.Author!.Id,
                        AuthorName = p.RepostOf.Author.Username
                    }
                })
                .ToListAsync();

            return Results.Ok(posts);
        });

        // GET /api/posts/user/{id} — посты конкретного пользователя
        g.MapGet("/user/{id:int}", async (int id, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var posts = await db.Posts
                .Where(p => p.AuthorId == id)
                .OrderByDescending(p => p.CreatedAt)
                .Select(p => new
                {
                    p.Id,
                    p.Content,
                    p.CreatedAt,
                    Author = new { p.Author!.Id, p.Author.Username },
                    LikesCount = p.Likes.Count,
                    LikedByMe = p.Likes.Any(l => l.UserId == me.Id)
                })
                .ToListAsync();

            return Results.Ok(posts);
        });

        // POST /api/posts — создать пост
        g.MapPost("", async (CreatePostDto dto, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();
            if (string.IsNullOrWhiteSpace(dto.Content))
                return Results.BadRequest(new { error = "Пустой пост" });

            var post = new Post { AuthorId = me.Id, Content = dto.Content };
            db.Posts.Add(post);
            await db.SaveChangesAsync();
            return Results.Ok(new { post.Id });
        });

        // POST /api/posts/{id}/like — переключить лайк (повторный вызов убирает лайк)
        g.MapPost("/{id:int}/like", async (int id, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var post = await db.Posts.Include(p => p.Likes).FirstOrDefaultAsync(p => p.Id == id);
            if (post is null) return Results.NotFound();

            var like = post.Likes.FirstOrDefault(l => l.UserId == me.Id);
            if (like is null) db.Likes.Add(new Like { PostId = id, UserId = me.Id });
            else db.Likes.Remove(like);

            await db.SaveChangesAsync();
            return Results.Ok(new { likes = post.Likes.Count, liked = like is null });
        });

        // POST /api/posts/{id}/repost — сделать репост
        g.MapPost("/{id:int}/repost", async (int id, HttpContext ctx, AppDbContext db) =>
        {
            var me = await ctx.GetCurrentUserAsync(db);
            if (me is null) return Results.Unauthorized();

            var original = await db.Posts.FindAsync(id);
            if (original is null) return Results.NotFound();

            var repost = new Post { AuthorId = me.Id, Content = "", RepostOfId = id };
            db.Posts.Add(repost);
            await db.SaveChangesAsync();
            return Results.Ok(new { repost.Id });
        });
    }

    public record CreatePostDto(string Content);
}
