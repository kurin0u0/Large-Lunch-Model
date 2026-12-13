package com.largelunch.infra.auth;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Set;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

@Component
public final class AuthSettings {
    private final boolean local;
    private final boolean secure;
    private final List<String> origins;
    private final byte[] internalToken;
    final String prefix;
    final String signingSecret;
    final String kid;
    final String previousSecret;
    final String previousKid;
    final String mailFrom;
    final String turnstileMode;
    final String turnstileSecret;
    final List<String> hostnames;
    public final int accessSeconds;
    public final int refreshDays;

    public AuthSettings(Environment env) {
        var profiles = List.of(env.getActiveProfiles());
        local = profiles.size() == 1 && Set.of("local", "ci").contains(profiles.getFirst());
        prefix = "llm:" + (profiles.isEmpty() ? "prod" : profiles.getFirst()) + ":auth:";
        secure = env.getProperty("AUTH_COOKIE_SECURE", Boolean.class, !local);
        origins =
                csv(
                        env.getProperty(
                                "AUTH_ALLOWED_ORIGINS",
                                local
                                        ? "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8080,http://127.0.0.1:8080"
                                        : ""));
        for (String origin : origins) {
            var uri = URI.create(origin);
            if (uri.getHost() == null
                    || !(uri.getScheme() + "://" + uri.getRawAuthority()).equals(origin)
                    || uri.getUserInfo() != null
                    || !("https".equals(uri.getScheme())
                            || (local && "http".equals(uri.getScheme())))) {
                throw new IllegalStateException("Invalid AUTH_ALLOWED_ORIGINS");
            }
        }
        String aiToken = env.getProperty("AI_TO_JAVA_TOKEN", "");
        String javaToken = env.getProperty("JAVA_TO_AI_TOKEN", "");
        internalToken = aiToken.getBytes(StandardCharsets.UTF_8);
        signingSecret = env.getProperty("JWT_SIGNING_SECRET", local ? randomToken() : "");
        kid = env.getProperty("JWT_KEY_ID", "v1");
        previousSecret = env.getProperty("JWT_PREVIOUS_SECRET", "");
        previousKid = env.getProperty("JWT_PREVIOUS_KEY_ID", "");
        accessSeconds = env.getProperty("JWT_ACCESS_TTL_SECONDS", Integer.class, 900);
        refreshDays = env.getProperty("REFRESH_TOKEN_TTL_DAYS", Integer.class, 7);
        if (kid.isBlank()
                || !safe(signingSecret)
                || !safe(aiToken)
                || aiToken.equals(signingSecret)
                || !safe(javaToken)
                || javaToken.equals(aiToken)
                || javaToken.equals(signingSecret)
                || (!previousSecret.isEmpty()
                        && (previousKid.isBlank()
                                || previousKid.equals(kid)
                                || !safe(previousSecret)
                                || previousSecret.equals(aiToken)
                                || previousSecret.equals(javaToken)
                                || previousSecret.equals(signingSecret)))
                || accessSeconds < 60
                || accessSeconds > 1800
                || refreshDays < 1
                || refreshDays > 14) {
            throw new IllegalStateException("Invalid JWT or service credentials / lifetime");
        }
        mailFrom =
                env.getProperty(
                        "MAIL_FROM_ADDRESS", local ? "no-reply@local.large-lunch.test" : "");
        String smtp = env.getProperty("spring.mail.host", "");
        turnstileMode = env.getProperty("TURNSTILE_MODE", local ? "mock" : "live");
        turnstileSecret = env.getProperty("TURNSTILE_SECRET_KEY", "");
        hostnames = csv(env.getProperty("TURNSTILE_ALLOWED_HOSTNAMES", ""));
        boolean dummy = turnstileSecret.matches("[123]x0+AA");
        if (origins.isEmpty()
                || !Set.of("mock", "test", "live").contains(turnstileMode)
                || ("live".equals(turnstileMode)
                        && (turnstileSecret.isBlank() || dummy || hostnames.isEmpty()))
                || ("test".equals(turnstileMode) && !dummy)
                || (!local
                        && (!secure
                                || !turnstileMode.equals("live")
                                || mailFrom.isBlank()
                                || mailFrom.endsWith(".test")
                                || smtp.isBlank()
                                || Set.of("localhost", "mailpit", "127.0.0.1").contains(smtp)
                                || hostnames.contains("localhost")
                                || hostnames.contains("127.0.0.1")))) {
            throw new IllegalStateException(
                    "Unsafe or missing auth, SMTP or Turnstile configuration");
        }
    }

    private boolean safe(String secret) {
        return secret.getBytes(StandardCharsets.UTF_8).length >= 32
                && !secret.isBlank()
                && (local || (!secret.startsWith("local-") && !secret.startsWith("CHANGE_ME")));
    }

    static String randomToken() {
        byte[] bytes = new byte[32];
        new SecureRandom().nextBytes(bytes);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
    }

    private static List<String> csv(String value) {
        return Arrays.stream(value.split(",")).map(String::trim).filter(s -> !s.isEmpty()).toList();
    }

    public boolean local() {
        return local;
    }

    public boolean secure() {
        return secure;
    }

    public List<String> origins() {
        return origins;
    }

    public boolean internal(String token) {
        return token != null
                && java.security.MessageDigest.isEqual(
                        internalToken, token.getBytes(StandardCharsets.UTF_8));
    }
}
