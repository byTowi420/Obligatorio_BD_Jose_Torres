using System.Net.Http.Headers;
using System.Net.Http.Json;

namespace FRONT_BD.Services;

public sealed class AuthState
{
    private readonly IHttpClientFactory _httpFactory;
    private bool _initialized;
    private bool _isAuthenticated;
    private string? _email;
    private string? _token;

    public AuthState(IHttpClientFactory httpFactory)
    {
        _httpFactory = httpFactory;
    }

    public bool IsAuthenticated => _isAuthenticated;
    public string? Email => _email;
    public string? Token => _token;

    public event Action? AuthenticationStateChanged;

    public async Task InitializeAsync()
    {
        if (_initialized)
            return;

        _initialized = true;
        await RefreshAsync();
    }

    public async Task RefreshAsync()
    {
        try
        {
            var client = _httpFactory.CreateClient("backend");
            var response = await client.GetAsync("/auth/me");

            if (response.IsSuccessStatusCode)
            {
                var payload = await response.Content.ReadFromJsonAsync<ApiResponse<UserResponse>>();
                if (payload?.ok == true && payload.data is not null)
                {
                    SetState(true, payload.data.email, _token);
                    return;
                }
            }

            SetState(false, null, null);
        }
        catch
        {
            SetState(false, null, null);
        }
    }

    public async Task<(bool Success, string? Error)> LoginAsync(string email, string password)
    {
        var client = _httpFactory.CreateClient("backend");
        var response = await client.PostAsJsonAsync("/auth/login", new
        {
            correo = email,
            contrasenia = password
        });

        var payload = await response.Content.ReadFromJsonAsync<ApiResponse<LoginResponse>>();

        if (response.IsSuccessStatusCode && payload?.ok == true && payload.data is not null)
        {
            SetState(true, payload.data.email, payload.data.token);
            return (true, null);
        }

        var error = payload?.error ?? "Credenciales inv\u00e1lidas.";
        SetState(false, null, null);
        return (false, error);
    }

    public async Task LogoutAsync()
    {
        try
        {
            var client = _httpFactory.CreateClient("backend");
            await client.PostAsync("/auth/logout", content: null);
        }
        catch
        {
            // Ignorar errores al cerrar sesi\u00f3n
        }
        finally
        {
            SetState(false, null, null);
        }
    }

    internal void MarkUnauthorized()
    {
        SetState(false, null, null);
    }

    private void SetState(bool isAuthenticated, string? email, string? token)
    {
        var changed = _isAuthenticated != isAuthenticated || _email != email || _token != token;

        _isAuthenticated = isAuthenticated;
        _email = email;
        _token = token;

        if (changed)
        {
            AuthenticationStateChanged?.Invoke();
        }
    }

    private record ApiResponse<T>(bool ok, T? data, string? error, object? meta);
    private record LoginResponse(string token, string email);
    private record UserResponse(string email);
}
