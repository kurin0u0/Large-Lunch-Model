package com.largelunch.auth;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.fasterxml.jackson.databind.JsonNode;
import com.largelunch.IntegrationTest;
import com.largelunch.app.auth.AuthService;
import com.largelunch.app.auth.SessionManager;
import com.largelunch.app.auth.TurnstileService;
import com.largelunch.app.recommendation.RecommendationService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.auth.Credentials.Purpose;
import com.largelunch.domain.recommendation.Actor;
import com.largelunch.domain.recommendation.Turn;
import com.largelunch.infra.auth.AccessTokenManager;
import com.largelunch.infra.auth.AuthRedisManager;
import com.largelunch.infra.recommendation.AiGateway;
import jakarta.servlet.http.Cookie;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.data.redis.RedisConnectionFailureException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.MediaType;
import org.springframework.mail.MailSendException;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.test.context.jdbc.Sql;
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
    @MockitoSpyBean JavaMailSender sender;
    @MockitoSpyBean SessionManager sessions;
    @MockitoSpyBean AiGateway gateway;
    @Autowired RecommendationService recommendations;
    @Autowired AuthService auth;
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
                                "REGISTER",
                                "turnstileToken",
                                mockToken("auth_email_code")))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.retryable").value(false))
                .andExpect(
                        header().string(
                                        "Retry-After",
                                        org.hamcrest.Matchers.matchesPattern(
                                                "[1-9]|[1-5][0-9]|60")));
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
        jdbc.update(
                "UPDATE auth_session SET revoked_at=UTC_TIMESTAMP(6) - INTERVAL 16 SECOND WHERE user_id=? AND replaced_by_session_id IS NOT NULL",
                first.userId());
        rotate(first.cookie())
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("SESSION_REVOKED"));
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

    @Test
    void racingRefreshReturnsOneCookieAndOneRetryWithoutRevokingTheWinner() throws Exception {
        var initial = register();
        var barrier = new CyclicBarrier(2);
        Callable<ResultActions> attempt =
                () -> {
                    barrier.await(5, TimeUnit.SECONDS);
                    return rotate(initial.cookie());
                };
        try (var pool = Executors.newVirtualThreadPerTaskExecutor()) {
            var a = pool.submit(attempt);
            var b = pool.submit(attempt);
            boolean aWon = a.get().andReturn().getResponse().getStatus() == 200;
            var winner = session(aWon ? a.get() : b.get());
            (aWon ? b.get() : a.get())
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.code").value("REFRESH_RETRY"))
                    .andExpect(header().doesNotExist("Set-Cookie"))
                    .andExpect(jsonPath("$.data.accessToken").doesNotExist());
            me(initial).andExpect(status().isUnauthorized());
            me(winner).andExpect(status().isOk());
            mvc.perform(post(AUTH + "logout").cookie(winner.cookie()).header("Origin", ORIGIN))
                    .andExpect(status().isOk());
            rotate(initial.cookie())
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.code").value("SESSION_REVOKED"));
        }
    }

    @Test
    void emailPressureEscalatesToChallengeAndAuditWhileIpStillHasAHardCap() throws Exception {
        var account = register();
        String ip = "192.0.2.23";
        for (int i = 0; i < 19; i++) codes.attempt(email, ip);
        var credentials = Map.of("email", email, "password", PASSWORD);
        postJson("login", credentials)
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("BOT_VERIFICATION_FAILED"));
        postJson("login", credentials).andExpect(status().isForbidden());
        var accepted =
                session(
                        postJson(
                                "login",
                                Map.of(
                                        "email",
                                        email,
                                        "password",
                                        PASSWORD,
                                        "turnstileToken",
                                        mockToken("auth_login"))));
        me(accepted).andExpect(status().isOk());
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM security_audit WHERE user_id=? AND actor_id=0 AND event_type='LOGIN_EMAIL_LIMIT'",
                                Integer.class,
                                account.userId()))
                .isOne();
        codes.attempt(email, ip);
        assertThatThrownBy(() -> codes.attempt("other@example.test", ip))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> assertThat(ex.code()).isEqualTo("AUTH_RATE_LIMITED"));
    }

    private String cooldown(Purpose purpose) {
        return "llm:local:auth:cooldown:" + purpose + ":" + AccessTokenManager.digest(email);
    }

    @Test
    void registrationBudgetCannotBlockPasswordResetAndIpBudgetSpansAllPurposes() {
        String ip = "192.0.2.24";
        for (var purpose : Purpose.values()) {
            for (int i = 0; i < 10; i++) {
                codes.issue(email, purpose, ip, "123456");
                redis.delete(cooldown(purpose));
            }
            assertThatThrownBy(() -> codes.issue(email, purpose, ip, "123456"))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            ex -> {
                                assertThat(ex.code()).isEqualTo("AUTH_RATE_LIMITED");
                                assertThat(ex.retryAfterSeconds()).isBetween(1L, 86400L);
                            });
        }
        assertThatThrownBy(() -> codes.issue("other@example.test", Purpose.REGISTER, ip, "123456"))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> {
                            assertThat(ex.code()).isEqualTo("AUTH_RATE_LIMITED");
                            assertThat(ex.retryAfterSeconds()).isBetween(3500L, 3600L);
                        });
    }

    @Test
    void failedSmtpRefundsCooldownAndDailyQuotaButNotIpAttempts() throws Exception {
        String ip = "192.0.2.25";
        doThrow(new MailSendException("simulated failure"))
                .when(sender)
                .send(any(SimpleMailMessage.class));
        for (int i = 0; i < 10; i++) {
            assertThatThrownBy(
                            () ->
                                    auth.sendCode(
                                            email,
                                            Purpose.REGISTER,
                                            mockToken("auth_email_code"),
                                            ip))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            ex -> assertThat(ex.code()).isEqualTo("EMAIL_DELIVERY_UNAVAILABLE"));
        }
        assertThatThrownBy(() -> codes.consume(email, Purpose.REGISTER, "000000"))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> assertThat(ex.code()).isEqualTo("VERIFICATION_CODE_EXPIRED"));
        assertThat(redis.opsForZSet().zCard("llm:local:auth:send:" + AccessTokenManager.digest(ip)))
                .isEqualTo(10L);
        doCallRealMethod().when(sender).send(any(SimpleMailMessage.class));
        codes.consume(email, Purpose.REGISTER, sendCode());
    }

    @Test
    void delayedSmtpFailureCannotRevokeTheNextCodeOrItsCooldown() {
        String ip = "192.0.2.26";
        doAnswer(
                        invocation -> {
                            redis.delete(cooldown(Purpose.REGISTER));
                            codes.issue(email, Purpose.REGISTER, ip, "123456");
                            throw new MailSendException("late failure");
                        })
                .when(sender)
                .send(any(SimpleMailMessage.class));
        assertThatThrownBy(
                        () ->
                                auth.sendCode(
                                        email, Purpose.REGISTER, mockToken("auth_email_code"), ip))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> assertThat(ex.code()).isEqualTo("EMAIL_DELIVERY_UNAVAILABLE"));
        assertThatThrownBy(() -> codes.issue(email, Purpose.REGISTER, ip, "654321"))
                .isInstanceOfSatisfying(
                        BizException.class,
                        ex -> assertThat(ex.code()).isEqualTo("AUTH_RATE_LIMITED"));
        codes.consume(email, Purpose.REGISTER, "123456");
    }

    @Test
    void trustedCorsAppliesBeforeAuthAndContentLimitWhileUnknownOriginsRemainBlocked()
            throws Exception {
        mvc.perform(
                        options("/api/v1/me")
                                .header("Origin", ORIGIN)
                                .header("Access-Control-Request-Method", "GET")
                                .header("Access-Control-Request-Headers", "Authorization"))
                .andExpect(status().isOk())
                .andExpect(header().string("Access-Control-Allow-Origin", ORIGIN));
        mvc.perform(
                        get("/api/v1/me")
                                .header("Origin", ORIGIN)
                                .header("Authorization", "Bearer invalid.jwt.token"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTH_REQUIRED"))
                .andExpect(header().string("Access-Control-Allow-Origin", ORIGIN))
                .andExpect(header().string("Access-Control-Allow-Credentials", "true"));
        mvc.perform(
                        get("/api/v1/me")
                                .header("Origin", "https://evil.test")
                                .header("Authorization", "Bearer invalid.jwt.token"))
                .andExpect(status().isForbidden())
                .andExpect(header().doesNotExist("Access-Control-Allow-Origin"));
        mvc.perform(
                        post(AUTH + "logout")
                                .header("Origin", "https://evil.test")
                                .header("Referer", ORIGIN + "/login"))
                .andExpect(status().isForbidden())
                .andExpect(header().doesNotExist("Set-Cookie"));
    }

    @Test
    void trustedCorsPreservesStreamSizeErrorsAndDatabaseFailures() throws Exception {
        mvc.perform(
                        post("/api/v1/recommendations/stream")
                                .header("Origin", ORIGIN)
                                .content(new byte[32769]))
                .andExpect(status().isPayloadTooLarge())
                .andExpect(jsonPath("$.code").value("REQUEST_TOO_LARGE"))
                .andExpect(header().string("Access-Control-Allow-Origin", ORIGIN))
                .andExpect(header().string("Access-Control-Allow-Credentials", "true"));
        doThrow(new DataAccessResourceFailureException("simulated failure"))
                .when(sessions)
                .authenticate("unavailable");
        mvc.perform(
                        get("/api/v1/me")
                                .header("Origin", ORIGIN)
                                .header("Authorization", "Bearer unavailable"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("SERVICE_UNAVAILABLE"))
                .andExpect(header().string("Access-Control-Allow-Origin", ORIGIN))
                .andExpect(header().string("Access-Control-Allow-Credentials", "true"));
    }

    @Test
    void verifiedEmailRequiredBeforeAnyRecommendationAdmission() throws Exception {
        var session = register();
        jdbc.update("UPDATE users SET email_verified=false WHERE id=?", session.userId());
        String id = recommendations.create(session.userId(), "Lunch").id();
        var command =
                Map.of(
                        "conversationId",
                        id,
                        "expectedConversationVersion",
                        0,
                        "message",
                        "Lunch",
                        "budget",
                        Map.of("amount", "12.00", "currency", "AUD", "scope", "MENU_SUBTOTAL"),
                        "filters",
                        Map.of("mode", "DINE_IN"),
                        "turnstileToken",
                        mockToken("ai_chat"));
        mvc.perform(
                        post("/api/v1/recommendations/stream")
                                .header("Origin", ORIGIN)
                                .header("Authorization", session.bearer())
                                .header("Idempotency-Key", UUID.randomUUID().toString())
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json.writeValueAsBytes(command)))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("EMAIL_VERIFICATION_REQUIRED"))
                .andExpect(header().string("Access-Control-Allow-Origin", ORIGIN));
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM ai_request WHERE user_id=?",
                                Long.class,
                                session.userId()))
                .isZero();
        codes.issue(email, Purpose.VERIFY_EMAIL, "192.0.2.18", "012345");
        mvc.perform(
                        post(AUTH + "email/verify")
                                .header("Authorization", session.bearer())
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json.writeValueAsBytes(Map.of("code", "012345"))))
                .andExpect(status().isOk());
        me(session).andExpect(jsonPath("$.data.emailVerified").value(true));
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM security_audit WHERE user_id=? AND event_type='EMAIL_VERIFIED'",
                                Long.class,
                                session.userId()))
                .isOne();
    }

    @Test
    @Sql("/catalog/demo.sql")
    void adminCannotDisableSelfAndDisablingAnotherAccountRevokesSessionsAndCancelsOutstandingWork()
            throws Exception {
        var target = register();
        var principal = sessions.authenticate(target.bearer().substring(7));
        var turn =
                new Turn(
                        recommendations.create(target.userId(), "Lunch").id(),
                        0,
                        "Lunch",
                        new Turn.Budget("12.00", "AUD", "MENU_SUBTOTAL"),
                        Map.of("mode", "DINE_IN"),
                        null);
        var job =
                recommendations.prepare(
                        new Actor(target.userId(), principal.sessionId()),
                        "auth-disable",
                        turn,
                        mockToken("ai_chat"));
        assertThat(recommendations.status(target.userId(), job.id()).state()).isEqualTo("ADMITTED");
        doNothing().when(gateway).cancel(job.id());
        String actorEmail = UUID.randomUUID() + "@example.test";
        codes.issue(actorEmail, Purpose.REGISTER, "192.0.2.17", "123456");
        var actor = auth.register(actorEmail, PASSWORD, "123456", mockToken("auth_register"));
        long admin = actor.token().user().id();
        jdbc.update("INSERT INTO user_role(user_id,role_code) VALUES (?,'ROLE_ADMIN')", admin);
        String bearer = "Bearer " + actor.token().accessToken();
        mvc.perform(post("/api/v1/admin/users/{id}/disable", admin).header("Authorization", bearer))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(
                        post("/api/v1/admin/users/{id}/disable", target.userId())
                                .header("Authorization", bearer))
                .andExpect(status().isOk());
        assertThat(recommendations.status(target.userId(), job.id()).state())
                .isEqualTo("CANCELLED");
        assertThat(recommendations.usage(target.userId())).containsEntry("active", 0L);
        verify(gateway).cancel(job.id());
        me(target).andExpect(status().isUnauthorized());
        rotate(target.cookie()).andExpect(status().isUnauthorized());
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM security_audit WHERE actor_id=? AND user_id=? AND event_type='ACCOUNT_DISABLED'",
                                Long.class,
                                admin,
                                target.userId()))
                .isOne();
    }

    @Test
    void loginRateLimitReflectsActualIpWindow() throws Exception {
        String ip = "192.0.2.53";
        for (int i = 0; i < 20; i++) codes.attempt(email, ip);
        var response =
                mvc.perform(
                                post(AUTH + "login")
                                        .with(
                                                r -> {
                                                    r.setRemoteAddr(ip);
                                                    return r;
                                                })
                                        .contentType(MediaType.APPLICATION_JSON)
                                        .content(
                                                json.writeValueAsBytes(
                                                        Map.of(
                                                                "email",
                                                                email,
                                                                "password",
                                                                PASSWORD))))
                        .andExpect(status().isTooManyRequests())
                        .andExpect(jsonPath("$.retryable").value(false))
                        .andReturn()
                        .getResponse();
        assertThat(Integer.parseInt(response.getHeader("Retry-After"))).isBetween(880, 900);
    }
}
