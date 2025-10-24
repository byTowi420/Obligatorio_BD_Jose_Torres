using System;
using System.Net;
using System.Net.Http.Headers;
using Microsoft.AspNetCore.WebUtilities;

namespace FRONT_BD.Services;

public sealed class AuthTokenHandler(AuthState authState) : DelegatingHandler
{
    private readonly AuthState _authState = authState;

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
    {
        await _authState.EnsureTokenLoadedAsync();
        var token = _authState.Token;
        var hadToken = !string.IsNullOrWhiteSpace(token);

        if (hadToken)
        {
            request.Headers.Remove("Authorization");
            request.Headers.TryAddWithoutValidation("Authorization", $"Bearer {token}");

            if (request.RequestUri is not null &&
                !string.IsNullOrWhiteSpace(request.RequestUri.ToString()) &&
                !string.Equals(request.Method.Method, HttpMethod.Get.Method, StringComparison.OrdinalIgnoreCase))
            {
                var uriString = request.RequestUri.ToString();
                var pathValue = request.RequestUri.AbsolutePath ?? string.Empty;
                if (!uriString.Contains("auth_token=") && !pathValue.StartsWith("/auth", StringComparison.OrdinalIgnoreCase))
                {
                    var newUri = new Uri(QueryHelpers.AddQueryString(uriString, "auth_token", token!));
                    request.RequestUri = newUri;
                }
            }
        }
        else
        {
            request.Headers.Remove("Authorization");
        }

        var response = await base.SendAsync(request, cancellationToken);

        var requestedPath = request.RequestUri?.AbsolutePath ?? "";
        if (response.StatusCode == HttpStatusCode.Unauthorized
            && hadToken
            && requestedPath.Equals("/auth/me", StringComparison.OrdinalIgnoreCase))
        {
            _authState.MarkUnauthorized();
        }


        return response;
    }
}

