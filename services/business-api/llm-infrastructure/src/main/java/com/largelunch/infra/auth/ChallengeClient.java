package com.largelunch.infra.auth;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.largelunch.common.error.BizException;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public final class ChallengeClient {
    private final RestClient siteverify;
    private final AuthSettings settings;
    private final StringRedisTemplate redis;

    public ChallengeClient(AuthSettings settings, StringRedisTemplate redis) {
        this.settings = settings;
        this.redis = redis;
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(2));
        factory.setReadTimeout(Duration.ofSeconds(3));
        this.siteverify =
                RestClient.builder()
                        .requestFactory(factory)
                        .baseUrl("https://challenges.cloudflare.com/turnstile/v0/siteverify")
                        .build();
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    record Verification(
            boolean success,
            String hostname,
            String action,
            @JsonProperty("error-codes") List<String> errors) {}

    public void verify(String token, String action) {
        if (token == null || token.isBlank() || token.length() > 2048) throw denied();
        try {
            if ("mock".equals(settings.turnstileMode)) {
                if (token.equals("mock:timeout")) throw unavailable();
                if (!token.startsWith("mock:" + action + ":")
                        || !token.matches("mock:[a-z_]+:[A-Za-z0-9_-]{8,100}")) {
                    throw denied();
                }
            } else {
                var body =
                        Map.of(
                                "secret",
                                settings.turnstileSecret,
                                "response",
                                token,
                                "idempotency_key",
                                UUID.randomUUID().toString());
                Verification result =
                        siteverify.post().body(body).retrieve().body(Verification.class);
                if (result == null
                        || (result.errors() != null && result.errors().contains("internal-error")))
                    throw unavailable();
                if (!result.success()) throw denied();
                if ("test".equals(settings.turnstileMode)) {
                    // Cloudflare's dummy response has no action. Never apply this branch to live
                    // traffic.
                    if (!"example.com".equals(result.hostname()) || result.action() != null)
                        throw denied();
                    return;
                }
                if (!action.equals(result.action())
                        || result.hostname() == null
                        || !settings.hostnames.contains(result.hostname())) {
                    throw denied();
                }
            }
            String key = settings.prefix + "challenge:" + AccessTokenManager.digest(token);
            if (!Boolean.TRUE.equals(
                    redis.opsForValue().setIfAbsent(key, "1", Duration.ofMinutes(5))))
                throw denied();
        } catch (RestClientException | DataAccessException e) {
            throw unavailable();
        }
    }

    private BizException denied() {
        return new BizException(
                403, "BOT_VERIFICATION_FAILED", "Complete a new verification challenge");
    }

    private BizException unavailable() {
        return new BizException(
                503, "BOT_VERIFICATION_UNAVAILABLE", "Verification service unavailable");
    }
}
