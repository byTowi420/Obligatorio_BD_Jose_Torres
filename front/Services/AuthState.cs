using System.Net;
using System.Net.Http.Json;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.JSInterop;

namespace FRONT_BD.Services;

public sealed class AuthState
{
    private readonly IHttpClientFactory _httpFactory;
    private readonly IJSRuntime _js;
    private readonly CookieContainer _cookies;
    private readonly Uri _backendBaseUri;
    private bool _initialized;
    private bool _sessionLoaded;
    private bool _isAuthenticated;
    private string? _email;
    private string? _token;

    private const string TokenStorageKey = "reservas.auth.token";
    private const string EmailStorageKey = "reservas.auth.email";

    public AuthState(IHttpClientFactory httpFactory, IJSRuntime js, CookieContainer cookies, Uri backendBaseUri)
    {
        _httpFactory = httpFactory;
        _js = js;
        _cookies = cookies;
        _backendBaseUri = backendBaseUri;
    }

    public bool IsAuthenticated => _isAuthenticated;
    public string? Email => _email;
    public string? Token => _token;
    public bool SessionLoaded => _sessionLoaded;

    public event Action? AuthenticationStateChanged;

    public async Task InitializeAsync()
    {
        if (_initialized)
            return;

        _initialized = true;
        await RefreshFromStorageAsync();
    }

    public async Task RefreshAsync()
    {
        if (string.IsNullOrWhiteSpace(_token))
        {
            _sessionLoaded = true;
            return;
        }

        HttpResponseMessage? response = null;
        try
        {
            var client = _httpFactory.CreateClient("backend");
            response = await client.GetAsync("/auth/me");
        }
        catch
        {
            // Ignorar errores de red
            _sessionLoaded = true;
            return;
        }

        if (response is null)
        {
            _sessionLoaded = true;
            return;
        }

        if (response.StatusCode is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden)
        {
            MarkUnauthorized();
            return;
        }

        if (response.IsSuccessStatusCode)
        {
            var payload = await response.Content.ReadFromJsonAsync<ApiResponse<UserResponse>>();
            if (payload?.ok == true && payload.data is not null)
            {
                UpdateState(true, payload.data.email, _token, persist: true);
                _sessionLoaded = true;
                return;
            }

            MarkUnauthorized();
            return;
        }

        _sessionLoaded = true;
    }

    public async Task<(bool Success, string? Error)> LoginAsync(string email, string password)
    {
        var client = _httpFactory.CreateClient("backend");
        try
        {
            var response = await client.PostAsJsonAsync("/auth/login", new
            {
                correo = email,
                contrasenia = password
            });

            var payload = await response.Content.ReadFromJsonAsync<ApiResponse<LoginResponse>>();
            if (response.IsSuccessStatusCode && payload?.ok == true && payload.data is not null)
            {
                UpdateState(true, payload.data.email, payload.data.token, persist: true);
                await RefreshAsync();
                _sessionLoaded = true;
                return (true, null);
            }

            var error = payload?.error ?? "Credenciales inválidas.";
            UpdateState(false, null, null, persist: true);
            return (false, error);
        }
        catch (Exception ex)
        {
            UpdateState(false, null, null, persist: true);
            return (false, ex.Message);
        }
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
            // Ignorar errores de red
        }
        finally
        {
            UpdateState(false, null, null, persist: true);
            _sessionLoaded = true;
        }
    }

    internal void MarkUnauthorized()
    {
        UpdateState(false, null, null, persist: true);
        AuthenticationStateChanged?.Invoke();
        _sessionLoaded = true;
    }


    public async Task EnsureSessionRestoredAsync()
    {
        if (_sessionLoaded)
            return;

        await RefreshFromStorageAsync();
        if (!string.IsNullOrWhiteSpace(_token))
        {
            await RefreshAsync();
        }
        else
        {
            UpdateState(false, null, null, persist: false);
            _sessionLoaded = true;
        }
    }

    public async Task EnsureTokenLoadedAsync()
    {
        if (string.IsNullOrWhiteSpace(_token))
            await RefreshFromStorageAsync();
    }

    private void UpdateState(bool isAuthenticated, string? email, string? token, bool persist)
    {
        var previousToken = _token;
        var changed = _isAuthenticated != isAuthenticated || _email != email || previousToken != token;
        _isAuthenticated = isAuthenticated;
        _email = email;
        _token = token;

        if (persist)
        {
            _ = PersistSessionAsync();
        }

        if (changed)
        {
            AuthenticationStateChanged?.Invoke();
        }

        if (!string.Equals(previousToken, _token, StringComparison.Ordinal))
        {
            UpdateAuthCookie(_token);
        }
    }

    private void UpdateAuthCookie(string? value)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(value))
            {
                var expired = new Cookie("AUTH_TOKEN", string.Empty)
                {
                    Path = "/",
                    Expires = DateTime.UtcNow.AddDays(-1)
                };
                _cookies.Add(_backendBaseUri, expired);
            }
            else
            {
                var cookie = new Cookie("AUTH_TOKEN", value)
                {
                    Path = "/",
                    HttpOnly = true,
                    Expires = DateTime.UtcNow.AddYears(10)
                };
                _cookies.Add(_backendBaseUri, cookie);
            }
        }
        catch (CookieException)
        {
            // Si no se pudo actualizar la cookie, lo ignoramos; las peticiones seguirán usando el header Bearer.
        }
    }

    private async Task RefreshFromStorageAsync()
    {
        try
        {
            var token = await _js.InvokeAsync<string?>("localStorage.getItem", TokenStorageKey);
            var email = await _js.InvokeAsync<string?>("localStorage.getItem", EmailStorageKey);

            if (!string.IsNullOrWhiteSpace(token))
            {
                UpdateState(true, string.IsNullOrWhiteSpace(email) ? null : email, token, persist: false);
            }
        }
        catch
        {
            // Ignorar fallos de acceso a storage (ej. prerender)
        }
    }

    private async Task PersistSessionAsync()
    {
        try
        {
            if (_isAuthenticated && !string.IsNullOrWhiteSpace(_token))
            {
                await _js.InvokeVoidAsync("localStorage.setItem", TokenStorageKey, _token);
                await _js.InvokeVoidAsync("localStorage.setItem", EmailStorageKey, _email ?? string.Empty);
            }
            else
            {
                await _js.InvokeVoidAsync("localStorage.removeItem", TokenStorageKey);
                await _js.InvokeVoidAsync("localStorage.removeItem", EmailStorageKey);
            }
        }
        catch
        {
            // Ignorar fallos de persistencia
        }
    }

    private record ApiResponse<T>(bool ok, T? data, string? error, object? meta);
    private record LoginResponse(string token, string email);
    private record UserResponse(string email);
}


