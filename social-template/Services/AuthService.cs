using System.Security.Cryptography;
using System.Text;

namespace SocialTemplate.Services;

// Хеширование паролей (PBKDF2) и генерация токенов сессий.
// Встроенные криптопримитивы .NET — дополнительных пакетов не нужно.
public static class AuthService
{
    public static void CreateHash(string password, out string hash, out string salt)
    {
        var saltBytes = RandomNumberGenerator.GetBytes(16);
        using var derive = new Rfc2898DeriveBytes(password, saltBytes, 100_000, HashAlgorithmName.SHA256);
        var hashBytes = derive.GetBytes(32);
        salt = Convert.ToBase64String(saltBytes);
        hash = Convert.ToBase64String(hashBytes);
    }

    public static bool Verify(string password, string hash, string salt)
    {
        var saltBytes = Convert.FromBase64String(salt);
        using var derive = new Rfc2898DeriveBytes(password, saltBytes, 100_000, HashAlgorithmName.SHA256);
        var computed = derive.GetBytes(32);
        var expected = Convert.FromBase64String(hash);
        return CryptographicOperations.FixedTimeEquals(computed, expected);
    }

    public static string NewToken() => Convert.ToBase64String(RandomNumberGenerator.GetBytes(32));
}
