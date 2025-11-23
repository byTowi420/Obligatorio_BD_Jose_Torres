using System.Net;
using System.Net.Http;
using System.Net.Sockets;

namespace FRONT_BD.Services;

/// <summary>
/// Fabrica scoped que entrega un <see cref="HttpClient"/> dedicado por circuito Blazor.
/// Cada cliente obtiene su propio <see cref="AuthTokenHandler"/> y <see cref="SocketsHttpHandler"/>,
/// evitando que multiples sesiones compartan handlers o cookies globales.
/// </summary>
public sealed class BackendHttpClientFactory : IHttpClientFactory, IDisposable
{
    private readonly IServiceProvider _services;
    private readonly Uri _baseUri;
    private HttpClient? _client;

    /// <summary>
    /// Inicializa la fabrica resolviendo el <see cref="IServiceProvider"/> scoped
    /// y la URI base configurada para el backend Flask.
    /// </summary>
    public BackendHttpClientFactory(IServiceProvider services, Uri backendBaseUri)
    {
        _services = services;
        _baseUri = backendBaseUri;
    }

    /// <summary>
    /// Devuelve siempre el mismo cliente por circuito, inicializandolo con el
    /// delegating handler que agrega tokens y preferencias de loopback.
    /// </summary>
    /// <param name="name">Nombre ignorado (contract de IHttpClientFactory).</param>
    /// <returns>Instancia cacheada de <see cref="HttpClient"/>.</returns>
    public HttpClient CreateClient(string name)
    {
        if (_client is not null)
        {
            return _client;
        }

        var authState = _services.GetRequiredService<AuthState>();
        var handler = new AuthTokenHandler(authState)
        {
            InnerHandler = CreateBackendHandler()
        };

        _client = new HttpClient(handler, disposeHandler: true)
        {
            BaseAddress = _baseUri
        };

        return _client;
    }

    /// <summary>
    /// Configura el handler HTTP deshabilitando cookies y prefiriendo loopback
    /// cuando el backend apunta a localhost.
    /// </summary>
    private HttpMessageHandler CreateBackendHandler()
    {
        var handler = new SocketsHttpHandler
        {
            UseCookies = false,
            AutomaticDecompression = DecompressionMethods.All
        };

        if (string.Equals(_baseUri.Host, "localhost", StringComparison.OrdinalIgnoreCase))
        {
            handler.ConnectCallback = ConnectWithLoopbackPreferenceAsync;
        }

        return handler;
    }

    /// <summary>
    /// Callback que intenta resolver loopback antes de recurrir al DNS estandar.
    /// </summary>
    private static ValueTask<Stream> ConnectWithLoopbackPreferenceAsync(SocketsHttpConnectionContext context, CancellationToken cancellationToken)
    {
        if (context.DnsEndPoint is null)
        {
            throw new InvalidOperationException("Se esperaba un DnsEndPoint para establecer la conexion.");
        }

        if (!string.Equals(context.DnsEndPoint.Host, "localhost", StringComparison.OrdinalIgnoreCase))
        {
            return ConnectUsingDnsAsync(context.DnsEndPoint, cancellationToken);
        }

        return ConnectLoopbackFirstAsync(context.DnsEndPoint.Port, cancellationToken);
    }

    /// <summary>
    /// Intenta conectarse primero a 127.0.0.1/::1 y, si falla, recurre al DNS.
    /// </summary>
    private static async ValueTask<Stream> ConnectLoopbackFirstAsync(int port, CancellationToken cancellationToken)
    {
        var stream = await TryConnectAsync(IPAddress.Loopback, port, cancellationToken).ConfigureAwait(false);
        if (stream is not null)
            return stream;

        stream = await TryConnectAsync(IPAddress.IPv6Loopback, port, cancellationToken).ConfigureAwait(false);
        if (stream is not null)
            return stream;

        return await ConnectUsingDnsAsync(new DnsEndPoint("localhost", port), cancellationToken).ConfigureAwait(false);
    }

    /// <summary>
    /// Resuelve todas las direcciones para el host y prueba IPv4 primero, luego IPv6.
    /// </summary>
    private static async ValueTask<Stream> ConnectUsingDnsAsync(DnsEndPoint endpoint, CancellationToken cancellationToken)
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

    /// <summary>
    /// Intenta abrir un <see cref="Socket"/> y lo expone como <see cref="NetworkStream"/> al caller.
    /// </summary>
    private static async Task<Stream?> TryConnectAsync(IPAddress address, int port, CancellationToken cancellationToken)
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

    /// <summary>
    /// Libera el cliente cacheado (y por consiguiente sus handlers).
    /// </summary>
    public void Dispose()
    {
        _client?.Dispose();
    }
}
