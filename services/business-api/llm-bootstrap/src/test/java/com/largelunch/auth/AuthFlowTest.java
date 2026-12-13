package com.largelunch.auth;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.fasterxml.jackson.databind.JsonNode;
import com.largelunch.IntegrationTest;
import com.largelunch.app.auth.TurnstileService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.auth.Credentials.Purpose;
import com.largelunch.infra.auth.AuthRedisManager;
import jakarta.servlet.http.Cookie;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.redis.RedisConnectionFailureException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.web.client.RestClient;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.utility.DockerImageName;

class AuthFlowTest extends IntegrationTest {
    private static final String AUTH = "/api/v1/auth/";
    private static final String ORIGIN = "http://localhost:3000";
    private static final String PASSWORD = "LocalOnly2026";
    private final String email = UUID.randomUUID() + "@example.test";
    // Mailpit v1.35.0 multi-architecture image, no SMTP traffic leaves the test environment.
    private static final GenericContainer<?> MAIL =
            new GenericContainer<>(
                            DockerImageName.parse(
                                    "axllent/mailpit@sha256:e8e223dffcee725fc0e54371980e4c640a8994bcc38426a381f71988ef0749ec"))
                    .withExposedPorts(1025, 8025);

    @DynamicPropertySource
    static void smtp(DynamicPropertyRegistry properties) {
        MAIL.start();
        properties.add("spring.mail.host", MAIL::getHost);
        properties.add("spring.mail.port", () -> MAIL.getMappedPort(1025));
    }

    @MockitoSpyBean StringRedisTemplate redis;
    @Autowired AuthRedisManager codes;
    @Autowired TurnstileService challenge;

    record Session(String bearer, Cookie cookie, long userId) {}

    private String mockToken(String action) {
        return "mock:" + action + ":" + UUID.randomUUID();
    }

    private ResultActions postJson(String path, Object payload) throws Exception {
        return mvc.perform(
                post(AUTH + path)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsBytes(payload)));
    }

    private String sendCode() throws Exception {
        postJson(
                        "email-codes",
                        Map.of(
                                "email",
                                " " + email.toUpperCase() + " ",
                                "purpose",
                                "REGISTER",
                                "turnstileToken",
                                mockToken("auth_email_code")))
                .andExpect(status().isOk());
        var inbox =
                RestClient.create(
                        "http://" + MAIL.getHost() + ":" + MAIL.getMappedPort(8025) + "/api/v1");
        var messages =
                inbox.get().uri("/messages").retrieve().body(JsonNode.class).path("messages");
        String id = null;
        for (var message : messages) {
            if (message.path("To").get(0).path("Address").asText().equals(email)) {
                id = message.path("ID").asText();
                break;
            }
        }
        assertThat(id).isNotBlank();
        var text =
                inbox.get()
                        .uri("/message/{id}", id)
                        .retrieve()
                        .body(JsonNode.class)
                        .path("Text")
                        .asText();
        var digits = Pattern.compile("[0-9]{6}").matcher(text);
        assertThat(digits.find()).isTrue();
        return digits.group();
    }

    private Session session(ResultActions result) throws Exception {
        var response =
                result.andExpect(status().isOk())
                        .andExpect(header().string("Cache-Control", "private, no-store"))
                        .andReturn()
                        .getResponse();
        var data = json.readTree(response.getContentAsByteArray()).path("data");
        assertThat(data.path("user").path("email").asText()).isEqualTo(email);
        assertThat(data.path("user").path("roles").get(0).asText()).isEqualTo("ROLE_USER");
        assertThat(data.has("refresh")).isFalse();
        var cookie = response.getCookie("llm_refresh");
        assertThat(cookie.isHttpOnly()).isTrue();
        assertThat(cookie.getPath()).isEqualTo("/api/v1/auth");
        assertThat(cookie.getAttribute("SameSite")).isEqualTo("Lax");
        return new Session(
                "Bearer " + data.path("accessToken").asText(),
                cookie,
                data.path("user").path("id").asLong());
    }

    private Session register() throws Exception {
        return session(
                postJson(
                        "register",
                        Map.of(
                                "email",
                                email,
                                "password",
                                PASSWORD,
                                "code",
                                sendCode(),
                                "turnstileToken",
                                mockToken("auth_register"))));
    }

    private ResultActions rotate(Cookie cookie) throws Exception {
        return mvc.perform(post(AUTH + "refresh").cookie(cookie).header("Origin", ORIGIN));
    }

    private ResultActions me(Session session) throws Exception {
        return mvc.perform(get("/api/v1/me").header("Authorization", session.bearer()));
    }

    @Test
    void registrationCooldownRotationAndReplayRevokeOnlyTheCompromisedFamily() throws Exception {
        var first = register();
        me(first)
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.emailVerified").value(true));
        postJson(
                        "email-codes",
                        Map.of(
                                "email",
                                email,
                                "purpose",
                                "RESET_PASSWORD",
                                "turnstileToken",
                                mockToken("auth_email_code")))
                .andExpect(status().isTooManyRequests());
        mvc.perform(post(AUTH + "refresh").cookie(first.cookie()))
                .andExpect(status().isForbidden());
        mvc.perform(
                        post(AUTH + "refresh")
                                .cookie(first.cookie())
                                .header("Origin", "https://invalid.test"))
                .andExpect(status().isForbidden());
        var other = session(postJson("login", Map.of("email", email, "password", PASSWORD)));
        var second = session(rotate(first.cookie()));
        assertThat(first.cookie().getValue()).isNotEqualTo(second.cookie().getValue());
        me(first).andExpect(status().isUnauthorized());
        me(second).andExpect(status().isOk());
        rotate(first.cookie()).andExpect(status().isUnauthorized());
        me(second).andExpect(status().isUnauthorized());
        rotate(second.cookie()).andExpect(status().isUnauthorized());
        me(other).andExpect(status().isOk());
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM security_audit WHERE user_id=? AND event_type='REFRESH_REPLAY'",
                                Integer.class,
                                first.userId()))
                .isEqualTo(1);
    }

    @Test
    void redisOutageStillChecksSessionLogoutAndStaleJwtInMysql() throws Exception {
        var first = register();
        doThrow(new RedisConnectionFailureException("simulated outage")).when(redis).opsForValue();
        me(first).andExpect(status().isOk());
        for (int i = 0; i < 2; ++i) {
            mvc.perform(
                            post(AUTH + "logout")
                                    .cookie(first.cookie())
                                    .header("Referer", ORIGIN + "/login"))
                    .andExpect(status().isOk())
                    .andExpect(cookie().maxAge("llm_refresh", 0));
        }
        me(first).andExpect(status().isUnauthorized());
    }

    @Test
    void resetRevokesEveryDeviceAndInvalidatesOldPassword() throws Exception {
        var first = register();
        var second = session(postJson("login", Map.of("email", email, "password", PASSWORD)));
        String newPassword = "NewSecret2026";
        redis.delete(
                "llm:local:auth:cooldown:"
                        + com.largelunch.infra.auth.AccessTokenManager.digest(email));
        codes.issue(email, Purpose.RESET_PASSWORD, "192.0.2.1", "012345");
        postJson(
                        "password/reset",
                        Map.of(
                                "email",
                                email,
                                "password",
                                newPassword,
                                "code",
                                "012345",
                                "turnstileToken",
                                mockToken("auth_password_reset")))
                .andExpect(status().isOk());
        me(first).andExpect(status().isUnauthorized());
        me(second).andExpect(status().isUnauthorized());
        rotate(second.cookie()).andExpect(status().isUnauthorized());
        postJson("login", Map.of("email", email, "password", PASSWORD))
                .andExpect(status().isUnauthorized());
        me(session(postJson("login", Map.of("email", email, "password", newPassword))))
                .andExpect(status().isOk());
    }

    @Test
    void adminAndInternalRoutesCannotBeUsedByOrdinaryAccounts() throws Exception {
        var first = register();
        mvc.perform(post("/api/v1/admin/users/1/disable").header("Authorization", first.bearer()))
                .andExpect(status().isForbidden());
        mvc.perform(
                        post("/internal/v1/ai-requests/test/claim")
                                .header("Authorization", first.bearer()))
                .andExpect(status().isUnauthorized());
        mvc.perform(
                        get("/api/v1/me")
                                .header(
                                        "Authorization",
                                        "Bearer local-ai-to-java-not-for-production-0000"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/me").header("Authorization", first.bearer() + "1"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/me")).andExpect(status().isUnauthorized());
        jdbc.update("UPDATE users SET status='DISABLED' WHERE id=?", first.userId());
        me(first)
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCOUNT_DISABLED"));
    }

    @Test
    void turnstileAndEmailCodesAreActionBoundAndSingleUseEvenUnderConcurrency() throws Exception {
        String token = mockToken("auth_register");
        assertThatThrownBy(() -> challenge.verify(token, "ai_chat"))
                .isInstanceOf(BizException.class);
        challenge.verify(token, "auth_register");
        assertThatThrownBy(() -> challenge.verify(token, "auth_register"))
                .isInstanceOf(BizException.class);
        assertThatThrownBy(() -> challenge.verify("mock:timeout", "ai_chat"))
                .isInstanceOfSatisfying(
                        BizException.class, ex -> assertThat(ex.status()).isEqualTo(503));
        String code = sendCode();
        assertThatThrownBy(() -> codes.consume(email, Purpose.RESET_PASSWORD, code))
                .isInstanceOf(BizException.class);
        var barrier = new CyclicBarrier(2);
        Callable<Boolean> consume =
                () -> {
                    barrier.await(5, TimeUnit.SECONDS);
                    try {
                        codes.consume(email, Purpose.REGISTER, code);
                        return true;
                    } catch (BizException e) {
                        return false;
                    }
                };
        try (var pool = Executors.newVirtualThreadPerTaskExecutor()) {
            var a = pool.submit(consume);
            var b = pool.submit(consume);
            assertThat(a.get()).isNotEqualTo(b.get());
        }
    }

    @Test
    void wrongCodesAreInvalidatedAndLoginFailuresRequireAChallenge() {
        codes.issue(email, Purpose.REGISTER, "192.0.2.1", "123456");
        for (int i = 0; i < 5; ++i) {
            assertThatThrownBy(() -> codes.consume(email, Purpose.REGISTER, "654321"))
                    .isInstanceOf(BizException.class);
            assertThat(codes.attempt(email, "192.0.2.1").challenge()).isFalse();
        }
        assertThat(codes.attempt(email, "192.0.2.1").challenge()).isTrue();
        assertThatThrownBy(() -> codes.consume(email, Purpose.REGISTER, "123456"))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> assertThat(ex.code()).isEqualTo("VERIFICATION_CODE_EXPIRED"));
    }
}
