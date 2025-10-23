using System.Net;
using System.Net.Http.Headers;

namespace FRONT_BD.Services;

public sealed class AuthTokenHandler(AuthState authState) : DelegatingHandler
{
    private readonly AuthState _authState = authState;

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
    {
        var token = _authState.Token;
        if (!string.IsNullOrWhiteSpace(token))
        {
            request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        }
        else
        {
            request.Headers.Authorization = null;
        }

        var response = await base.SendAsync(request, cancellationToken);

        if (response.StatusCode == HttpStatusCode.Unauthorized)
        {
            _authState.MarkUnauthorized();
        }

        return response;
    }
}
