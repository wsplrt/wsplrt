using System.Collections.Generic;

namespace SocialTemplate.Models;

// Пост в ленте новостей
public class Post
{
    public int Id { get; set; }
    public int AuthorId { get; set; }
    public User? Author { get; set; }

    public string Content { get; set; } = string.Empty;
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Если пост — это репост, здесь ссылка на оригинальный пост
    public int? RepostOfId { get; set; }
    public Post? RepostOf { get; set; }

    public ICollection<Like> Likes { get; set; } = new List<Like>();
}
