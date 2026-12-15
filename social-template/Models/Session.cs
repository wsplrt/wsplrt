namespace SocialTemplate.Models;

// Простая сессия: при входе генерируется токен,
// который клиент потом шлёт в заголовке Authorization: Bearer <token>
public class Session
{
    public int Id { get; set; }
    public int UserId { get; set; }
    public User? User { get; set; }
    public string Token { get; set; } = string.Empty;
    public DateTime ExpiresAt { get; set; }
}
