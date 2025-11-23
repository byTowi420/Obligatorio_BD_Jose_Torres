
using System.Net;
using System.Net.Http.Json;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.JSInterop;

namespace FRONT_BD.Services;

/// <summary>
/// Servicio singleton que sincroniza el estado de autenticacion entre el backend Flask,
/// el almacenamiento local del navegador y los componentes Blazor que reaccionan al
/// evento <see cref="AuthenticationStateChanged"/>.
/// Tambien expone helpers para login/logout y revalida la sesion llamando a /auth/me.
/// </summary>
public sealed class AuthState
{
    private readonly IHttpClientFactory _httpFactory;
    private readonly IJSRuntime _js;
    private bool _initialized;
    private bool _sessionLoaded;
    private bool _isAuthenticated;
    private string? _email;
    private string? _token;
    private string? _role;

    private const string TokenStorageKey = "reservas.auth.token";
    private const string EmailStorageKey = "reservas.auth.email";
    private const string RoleStorageKey = "reservas.auth.role";

    /// <summary>
    /// Crea una instancia inyectando la fabrica de HttpClient y el runtime JS
    /// que se usa para sincronizar el estado con localStorage.
    /// </summary>
    public AuthState(IHttpClientFactory httpFactory, IJSRuntime js)
    {
        _httpFactory = httpFactory;
        _js = js;
    }

    /// <summary>Indica si existe un token valido cargado en memoria.</summary>
    public bool IsAuthenticated => _isAuthenticated;

    /// <summary>Correo electronico asociado al token vigente.</summary>
    public string? Email => _email;

    /// <summary>Token HMAC que se enviara en los requests al backend.</summary>
    public string? Token => _token;

    /// <summary>Rol normalizado (admin/bi/user) resultante del token actual.</summary>
    public string? Role => _role;

    /// <summary>True cuando la sesion ya fue restaurada desde storage/backend.</summary>
    public bool SessionLoaded => _sessionLoaded;

    /// <summary>Evento que se dispara cada vez que cambian token, email o rol.</summary>
    public event Action? AuthenticationStateChanged;

    /// <summary>
    /// Se llama una unica vez por circuito/layout para cargar el estado persistido
    /// antes de que otros componentes dependan del resultado.
    /// </summary>
    public async Task InitializeAsync()
    {
        if (_initialized)
            return;

        _initialized = true;
        await RefreshFromStorageAsync();
    }

    /// <summary>
    /// Revalida el token en memoria contra /auth/me. Si el backend devuelve 401/403,
    /// se limpia la sesion local para forzar que la UI redirija al login.
    /// </summary>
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
                UpdateState(true, payload.data.email, _token, payload.data.role, persist: true);
                _sessionLoaded = true;
                return;
            }

            MarkUnauthorized();
            return;
        }

        _sessionLoaded = true;
    }

    /// <summary>
    /// Intenta hacer login con /auth/login, persiste el token retornado y luego
    /// vuelve a validar la sesion para poblar email/rol.
    /// </summary>
    /// <param name="email">Correo institucional del usuario.</param>
    /// <param name="password">Contrasena ingresada en el formulario.</param>
    /// <returns>Tuple con bandera de exito y mensaje de error cuando corresponde.</returns>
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
                UpdateState(true, payload.data.email, payload.data.token, payload.data.role, persist: true);
                await RefreshAsync();
                _sessionLoaded = true;
                return (true, null);
            }

            var error = payload?.error ?? "Credenciales invalidas.";
            UpdateState(false, null, null, null, persist: true);
            return (false, error);
        }
        catch (Exception ex)
        {
            UpdateState(false, null, null, null, persist: true);
            return (false, ex.Message);
        }
    }

    /// <summary>
    /// Invoca /auth/logout y limpia cualquier token persistido sin importar el resultado.
    /// </summary>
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
            UpdateState(false, null, null, null, persist: true);
            _sessionLoaded = true;
        }
    }

    /// <summary>
    /// Limpia la sesion, notifica a los suscriptores y marca la sesion como cargada.
    /// Se usa cuando /auth/me responde 401.
    /// </summary>
    internal void MarkUnauthorized()
    {
        UpdateState(false, null, null, null, persist: true);
        AuthenticationStateChanged?.Invoke();
        _sessionLoaded = true;
    }

    /// <summary>
    /// Garantiza que la sesion (token/email/rol) este restaurada desde localStorage
    /// y, si hay token, fuerza una revalidacion inmediata contra el backend.
    /// </summary>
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
            UpdateState(false, null, null, null, persist: false);
            _sessionLoaded = true;
        }
    }

    /// <summary>
    /// Carga el token desde storage si aun no esta en memoria. No golpea al backend.
    /// </summary>
    public async Task EnsureTokenLoadedAsync()
    {
        if (string.IsNullOrWhiteSpace(_token))
            await RefreshFromStorageAsync();
    }

    /// <summary>
    /// Actualiza las banderas internas y dispara la persistencia/eventos cuando corresponde.
    /// </summary>
    private void UpdateState(bool isAuthenticated, string? email, string? token, string? role, bool persist)
    {
        var previousToken = _token;
        var previousRole = _role;
        var normalizedRole = isAuthenticated && !string.IsNullOrWhiteSpace(role)
            ? role!.Trim().ToLowerInvariant()
            : null;

        var changed = _isAuthenticated != isAuthenticated
                      || _email != email
                      || previousToken != token
                      || !string.Equals(previousRole, normalizedRole, StringComparison.Ordinal);

        _isAuthenticated = isAuthenticated;
        _email = email;
        _token = token;
        _role = normalizedRole;

        if (persist)
        {
            _ = PersistSessionAsync();
        }

        if (changed)
        {
            AuthenticationStateChanged?.Invoke();
        }
    }

    /// <summary>
    /// Lee token/email/rol desde localStorage y, si encuentra datos consistentes,
    /// actualiza el estado sin persistir nuevamente.
    /// </summary>
    private async Task RefreshFromStorageAsync()
    {
        try
        {
            var token = await _js.InvokeAsync<string?>("localStorage.getItem", TokenStorageKey);
            var email = await _js.InvokeAsync<string?>("localStorage.getItem", EmailStorageKey);
            var role = await _js.InvokeAsync<string?>("localStorage.getItem", RoleStorageKey);

            if (!string.IsNullOrWhiteSpace(token))
            {
                var normalizedEmail = string.IsNullOrWhiteSpace(email) ? null : email;
                var storedRole = string.IsNullOrWhiteSpace(role) ? null : role;
                UpdateState(true, normalizedEmail, token, storedRole, persist: false);
            }
        }
        catch
        {
            // Ignorar fallos de acceso a storage (ej. prerender)
        }
    }

    /// <summary>
    /// Sincroniza el estado actual con localStorage (set/remove segun haya token).
    /// </summary>
    private async Task PersistSessionAsync()
    {
        try
        {
            if (_isAuthenticated && !string.IsNullOrWhiteSpace(_token))
            {
                await _js.InvokeVoidAsync("localStorage.setItem", TokenStorageKey, _token);
                await _js.InvokeVoidAsync("localStorage.setItem", EmailStorageKey, _email ?? string.Empty);
                await _js.InvokeVoidAsync("localStorage.setItem", RoleStorageKey, _role ?? string.Empty);
            }
            else
            {
                await _js.InvokeVoidAsync("localStorage.removeItem", TokenStorageKey);
                await _js.InvokeVoidAsync("localStorage.removeItem", EmailStorageKey);
                await _js.InvokeVoidAsync("localStorage.removeItem", RoleStorageKey);
            }
        }
        catch
        {
            // Ignorar fallos de persistencia
        }
    }

    private record ApiResponse<T>(bool ok, T? data, string? error, object? meta);
    private record LoginResponse(string token, string email, string? role);
    private record UserResponse(string email, string? role);
}
