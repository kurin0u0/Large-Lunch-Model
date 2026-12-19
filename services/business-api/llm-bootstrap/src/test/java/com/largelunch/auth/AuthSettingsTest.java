package com.largelunch.auth;

import static org.assertj.core.api.Assertions.*;

import com.largelunch.common.error.BizException;
import com.largelunch.infra.auth.AccessTokenManager;
import com.largelunch.infra.auth.AuthSettings;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

class AuthSettingsTest {
    private static MockEnvironment production() {
        var env = new MockEnvironment();
        env.setActiveProfiles("prod");
        return env.withProperty("JWT_SIGNING_SECRET", "a".repeat(40))
                .withProperty("AI_TO_JAVA_TOKEN", "b".repeat(40))
                .withProperty("JAVA_TO_AI_TOKEN", "c".repeat(40))
                .withProperty("AUTH_ALLOWED_ORIGINS", "https://app.example.org")
                .withProperty("TURNSTILE_SECRET_KEY", "d".repeat(40))
                .withProperty("TURNSTILE_ALLOWED_HOSTNAMES", "app.example.org")
                .withProperty("MAIL_FROM_ADDRESS", "mail@example.org")
                .withProperty("spring.mail.host", "smtp.example.org");
    }

    private static void rejected(String property, String... values) {
        for (String value : values) {
            var env = production().withProperty(property, value);
            assertThatThrownBy(() -> new AuthSettings(env))
                    .as(property)
                    .isInstanceOf(IllegalStateException.class);
        }
    }

    @Test
    void productionRequiresIndependentCredentialsAndLiveServices() {
        assertThat(new AuthSettings(production()).secure()).isTrue();
        rejected(
                "JWT_SIGNING_SECRET",
                "",
                "short",
                "local-" + "e".repeat(32),
                "CHANGE_ME" + "e".repeat(32),
                "b".repeat(40));
        rejected("AI_TO_JAVA_TOKEN", "", "c".repeat(40));
        rejected("JAVA_TO_AI_TOKEN", "short", "a".repeat(40));
        rejected("JWT_KEY_ID", " ");
        rejected("JWT_ACCESS_TTL_SECONDS", "59", "1801");
        rejected("REFRESH_TOKEN_TTL_DAYS", "0", "15");
        rejected("AUTH_COOKIE_SECURE", "false");
        rejected(
                "AUTH_ALLOWED_ORIGINS",
                "",
                "http://app.example.org",
                "https://app.example.org/",
                "https://name@app.example.org");
        rejected("TURNSTILE_MODE", "mock", "test", "other");
        rejected("TURNSTILE_SECRET_KEY", "", "1x000000AA");
        rejected("TURNSTILE_ALLOWED_HOSTNAMES", "", "localhost", "127.0.0.1");
        rejected("MAIL_FROM_ADDRESS", "", "no-reply@local.test");
        rejected("spring.mail.host", "", "localhost", "mailpit", "127.0.0.1");
        var mixed = production().withProperty("TURNSTILE_MODE", "mock");
        mixed.setActiveProfiles("local", "prod");
        assertThatThrownBy(() -> new AuthSettings(mixed)).isInstanceOf(IllegalStateException.class);
    }

    @Test
    void rotationAcceptsPreviousKeyOnlyDuringOverlapAndOnlyForItsKid() {
        var now = Instant.parse("2026-12-19T00:00:00Z");
        var clock = Clock.fixed(now, ZoneOffset.UTC);
        var old = new AccessTokenManager(new AuthSettings(production()), clock);
        String previous = old.issue(9L, "old-session", List.of("ROLE_USER"), now.plusSeconds(300));
        var env =
                production()
                        .withProperty("JWT_KEY_ID", "v2")
                        .withProperty("JWT_SIGNING_SECRET", "z".repeat(40))
                        .withProperty("JWT_PREVIOUS_SECRET", "a".repeat(40))
                        .withProperty("JWT_PREVIOUS_KEY_ID", "v1");
        var rolling = new AccessTokenManager(new AuthSettings(env), clock);
        assertThat(rolling.verify(previous).sessionId()).isEqualTo("old-session");
        String fresh = rolling.issue(9L, "new-session", List.of("ROLE_USER"), now.plusSeconds(300));
        assertThatThrownBy(() -> old.verify(fresh)).isInstanceOf(BizException.class);
        var current =
                new AccessTokenManager(
                        new AuthSettings(env.withProperty("JWT_PREVIOUS_SECRET", "")), clock);
        assertThat(current.verify(fresh).sessionId()).isEqualTo("new-session");
        assertThatThrownBy(() -> current.verify(previous)).isInstanceOf(BizException.class);
        env.setProperty("JWT_PREVIOUS_SECRET", "a".repeat(40));
        env.setProperty("JWT_PREVIOUS_KEY_ID", "v2");
        assertThatThrownBy(() -> new AuthSettings(env)).isInstanceOf(IllegalStateException.class);
        env.setProperty("JWT_PREVIOUS_KEY_ID", "v1");
        for (String value : List.of("short", "b".repeat(40), "c".repeat(40), "z".repeat(40))) {
            env.setProperty("JWT_PREVIOUS_SECRET", value);
            assertThatThrownBy(() -> new AuthSettings(env))
                    .isInstanceOf(IllegalStateException.class);
        }
    }
}
