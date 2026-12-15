namespace SocialTemplate.Models;

// Статус дружеской связи
public enum FriendshipStatus
{
    Pending,   // заявка отправлена, ждёт принятия
    Accepted   // теперь друзья
}

// Связь «друг ↔ друг» (самоссылочная: пользователь делает заявку другому)
public class Friendship
{
    public int Id { get; set; }

    public int RequesterId { get; set; }   // кто отправил заявку
    public User? Requester { get; set; }

    public int AddresseeId { get; set; }   // кому отправили заявку
    public User? Addressee { get; set; }

    public FriendshipStatus Status { get; set; } = FriendshipStatus.Pending;
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
}
