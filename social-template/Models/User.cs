using System.Collections.Generic;

namespace SocialTemplate.Models;

// Пользователь соцсети
public class User
{
    public int Id { get; set; }
    public string Username { get; set; } = string.Empty;

    // Почта сохраняется при регистрации, но НЕ подтверждается —
    // никакого кода по email мы не запрашиваем и не проверяем.
    // Nullable: при регистрации без почты пишем null (в unique-индексе
    // PostgreSQL несколько NULL не конфликтуют).
    public string? Email { get; set; }

    public string PasswordHash { get; set; } = string.Empty; // хеш пароля (PBKDF2)
    public string Salt { get; set; } = string.Empty;         // соль для хеша
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Навигационные свойства EF (для удобства запросов)
    public ICollection<Post> Posts { get; set; } = new List<Post>();
    public ICollection<Friendship> SentRequests { get; set; } = new List<Friendship>();
    public ICollection<Friendship> ReceivedRequests { get; set; } = new List<Friendship>();
}
