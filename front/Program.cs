using FRONT_BD.Components;
using FRONT_BD.Services;

// Punto de entrada del frontend Blazor Server. Aquí se configura el HttpClient que
// habla con el backend Flask, se resuelven las URL/IP de loopback y se registran los
// servicios que comparten estado de autenticación en toda la app.
var builder = WebApplication.CreateBuilder(args);

// Permite apuntar a otro backend via appsettings; si no hay valor, usa localhost:5000.
var backendBaseUri = ResolveBackendBaseUri(builder.Configuration["Backend:BaseUrl"]);

builder.Services.AddSingleton(backendBaseUri);
builder.Services.AddScoped<AuthState>();
builder.Services.AddScoped<IHttpClientFactory, BackendHttpClientFactory>();

builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents();

var app = builder.Build();

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/Error", createScopeForErrors: true);
    app.UseHsts();
}

app.UseHttpsRedirection();
app.UseStaticFiles();
app.UseAntiforgery();

app.MapRazorComponents<App>()
    .AddInteractiveServerRenderMode();

app.Run();

static Uri ResolveBackendBaseUri(string? configuredBaseUrl)
{
    const string DefaultBackend = "http://localhost:5000";

    if (!Uri.TryCreate(string.IsNullOrWhiteSpace(configuredBaseUrl) ? DefaultBackend : configuredBaseUrl,
            UriKind.Absolute, out var parsed))
    {
        parsed = new Uri(DefaultBackend);
    }

    if (string.Equals(parsed.Host, "127.0.0.1", StringComparison.OrdinalIgnoreCase))
    {
        var normalized = new UriBuilder(parsed) { Host = "localhost" };
        parsed = normalized.Uri;
    }

    return parsed;
}

// Fabrica de HttpMessageHandler sin cookies compartidas y con preferencia por loopback.
