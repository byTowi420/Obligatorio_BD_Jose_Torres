using System.Net;
using System.Net.Sockets;
using System.IO;
using FRONT_BD.Components;
using FRONT_BD.Services;

var builder = WebApplication.CreateBuilder(args);

var backendBaseUri = ResolveBackendBaseUri(builder.Configuration["Backend:BaseUrl"]);

builder.Services.AddSingleton(backendBaseUri);
builder.Services.AddSingleton(new CookieContainer());
builder.Services.AddScoped<AuthState>();
builder.Services.AddTransient<AuthTokenHandler>();

builder.Services.AddHttpClient("backend", client =>
{
    client.BaseAddress = backendBaseUri;
})
.ConfigurePrimaryHttpMessageHandler(sp => CreateBackendHandler(sp, backendBaseUri))
.AddHttpMessageHandler<AuthTokenHandler>();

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

static HttpMessageHandler CreateBackendHandler(IServiceProvider services, Uri backendBaseUri)
{
    var cookies = services.GetRequiredService<CookieContainer>();
    var handler = new SocketsHttpHandler
    {
        CookieContainer = cookies,
        UseCookies = true,
        AutomaticDecompression = DecompressionMethods.All
    };

    if (string.Equals(backendBaseUri.Host, "localhost", StringComparison.OrdinalIgnoreCase))
    {
        handler.ConnectCallback = ConnectWithLoopbackPreferenceAsync;
    }

    return handler;
}

static ValueTask<Stream> ConnectWithLoopbackPreferenceAsync(SocketsHttpConnectionContext context, CancellationToken cancellationToken)
{
    if (context.DnsEndPoint is null)
    {
        throw new InvalidOperationException("Se esperaba un DnsEndPoint para establecer la conexión.");
    }

    if (!string.Equals(context.DnsEndPoint.Host, "localhost", StringComparison.OrdinalIgnoreCase))
    {
        return ConnectUsingDnsAsync(context.DnsEndPoint, cancellationToken);
    }

    return ConnectLoopbackFirstAsync(context.DnsEndPoint.Port, cancellationToken);
}

static async ValueTask<Stream> ConnectLoopbackFirstAsync(int port, CancellationToken cancellationToken)
{
    var stream = await TryConnectAsync(IPAddress.Loopback, port, cancellationToken).ConfigureAwait(false);
    if (stream is not null)
        return stream;

    stream = await TryConnectAsync(IPAddress.IPv6Loopback, port, cancellationToken).ConfigureAwait(false);
    if (stream is not null)
        return stream;

    return await ConnectUsingDnsAsync(new DnsEndPoint("localhost", port), cancellationToken).ConfigureAwait(false);
}

static async ValueTask<Stream> ConnectUsingDnsAsync(DnsEndPoint endpoint, CancellationToken cancellationToken)
{
    IPAddress[] addresses;
    try
    {
        addresses = await Dns.GetHostAddressesAsync(endpoint.Host).ConfigureAwait(false);
    }
    catch (SocketException ex)
    {
        throw new HttpRequestException($"No se pudo resolver el host '{endpoint.Host}'.", ex);
    }

    if (addresses.Length == 0)
    {
        throw new HttpRequestException($"No se encontraron direcciones para '{endpoint.Host}'.");
    }

    foreach (var address in addresses)
    {
        if (address.AddressFamily != AddressFamily.InterNetwork)
            continue;

        var stream = await TryConnectAsync(address, endpoint.Port, cancellationToken).ConfigureAwait(false);
        if (stream is not null)
            return stream;
    }

    foreach (var address in addresses)
    {
        if (address.AddressFamily != AddressFamily.InterNetworkV6)
            continue;

        var stream = await TryConnectAsync(address, endpoint.Port, cancellationToken).ConfigureAwait(false);
        if (stream is not null)
            return stream;
    }

    throw new HttpRequestException($"No se pudo conectar a {endpoint.Host}:{endpoint.Port}.");
}

static async Task<Stream?> TryConnectAsync(IPAddress address, int port, CancellationToken cancellationToken)
{
    var socket = new Socket(address.AddressFamily, SocketType.Stream, ProtocolType.Tcp)
    {
        NoDelay = true
    };

    if (address.AddressFamily == AddressFamily.InterNetworkV6)
    {
        socket.DualMode = true;
    }

    try
    {
        await socket.ConnectAsync(new IPEndPoint(address, port), cancellationToken).ConfigureAwait(false);
        return new NetworkStream(socket, ownsSocket: true);
    }
    catch
    {
        socket.Dispose();
        return null;
    }
}
