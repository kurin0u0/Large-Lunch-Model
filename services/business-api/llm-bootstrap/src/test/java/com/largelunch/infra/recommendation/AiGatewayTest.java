package com.largelunch.infra.recommendation;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.recommendation.Turn;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.IntStream;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class AiGatewayTest {
    private static final String REGISTRY =
            """
            {"provider":"openai","model":"gpt-4.1-mini-2025-04-14","persona":"lunch-guide-v1",
             "skill":"budget-lunch-v1","capabilities":["recommendation"],"internal":"private"}
            """;
    private final AtomicInteger reads = new AtomicInteger();
    private final AtomicLong ticker = new AtomicLong();
    private volatile int status = 200;
    private volatile String body = REGISTRY;
    private HttpServer server;
    private AiGateway gateway;

    @BeforeEach
    void setUp() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext(
                "/internal/v1/agents",
                exchange -> {
                    reads.incrementAndGet();
                    try (exchange) {
                        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
                        exchange.getResponseHeaders().set("Content-Type", "application/json");
                        exchange.sendResponseHeaders(status, bytes.length);
                        exchange.getResponseBody().write(bytes);
                    }
                });
        server.createContext(
                "/internal/v1/recommendations/stream",
                exchange -> {
                    try (exchange) {
                        exchange.getRequestBody().readAllBytes();
                        byte[] data = body.getBytes(StandardCharsets.UTF_8);
                        exchange.getResponseHeaders()
                                .set(
                                        "Content-Type",
                                        status == 200 ? "text/event-stream" : "application/json");
                        exchange.sendResponseHeaders(status, data.length);
                        exchange.getResponseBody().write(data);
                    }
                });
        server.start();
        gateway =
                new AiGateway(
                        "http://127.0.0.1:" + server.getAddress().getPort(),
                        "a".repeat(40),
                        "b".repeat(40),
                        "openai",
                        "",
                        new ObjectMapper(),
                        ticker::get);
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    private void advance(long seconds) {
        ticker.addAndGet(Duration.ofSeconds(seconds).toNanos());
    }

    private void assertUnavailable() {
        assertThatThrownBy(gateway::agents)
                .isInstanceOfSatisfying(
                        BizException.class,
                        error -> {
                            assertThat(error.status()).isEqualTo(503);
                            assertThat(error.code()).isEqualTo("AI_TEMPORARILY_UNAVAILABLE");
                        });
    }

    @Test
    void concurrentReadsShareOneLoadAndRefreshTheDisplayedModelAtSixtySeconds() throws Exception {
        try (var pool = Executors.newFixedThreadPool(8)) {
            var requests =
                    IntStream.range(0, 16).mapToObj(i -> pool.submit(gateway::agents)).toList();
            for (var request : requests) {
                var registry = request.get();
                assertThat(registry.has("internal")).isFalse();
                assertThat(registry.path("model").textValue()).isEqualTo("gpt-4.1-mini-2025-04-14");
                ((ObjectNode) registry).removeAll();
            }
        }
        body = REGISTRY.replace("mini", "nano");
        advance(59);
        assertThat(gateway.agents().path("model").textValue()).isEqualTo("gpt-4.1-mini-2025-04-14");
        assertThat(reads.get()).isOne();
        advance(1);
        assertThat(gateway.agents().path("model").textValue()).isEqualTo("gpt-4.1-nano-2025-04-14");
        assertThat(reads.get()).isEqualTo(2);
    }

    @Test
    void outagesAreThrottledAndNeverExtendTheLastSuccessfulSnapshot() {
        var first = gateway.agents();
        status = 503;
        advance(60);
        assertThat(gateway.agents()).isEqualTo(first);
        advance(4);
        assertThat(gateway.agents()).isEqualTo(first);
        assertThat(reads.get()).isEqualTo(2);
        advance(235);
        assertThat(gateway.agents()).isEqualTo(first);
        advance(1);
        assertUnavailable();
        assertThat(reads.get()).isEqualTo(3);
        advance(4);
        status = 200;
        assertThat(gateway.agents()).isEqualTo(first);
        assertThat(reads.get()).isEqualTo(4);
    }

    @Test
    void coldFailureDoesNotHammerTheServiceAndCanRecover() {
        status = 503;
        assertUnavailable();
        assertUnavailable();
        assertThat(reads.get()).isOne();
        status = 200;
        advance(5);
        assertThat(gateway.agents().path("provider").textValue()).isEqualTo("openai");
        assertThat(reads.get()).isEqualTo(2);
    }

    @Test
    void rejectsInvalidRegistriesInsteadOfMaskingConfigurationErrors() {
        gateway.agents();
        advance(60);
        body = REGISTRY.replace("openai", "mock");
        assertUnavailable();
        advance(5);
        body = REGISTRY.replace("gpt-4.1-mini-2025-04-14", "");
        assertUnavailable();
        advance(5);
        status = 401;
        assertUnavailable();
    }

    private AiGateway.Choice call() {
        var turn =
                new Turn(
                        UUID.randomUUID().toString(),
                        0,
                        "test",
                        new Turn.Budget("12", "AUD", "MENU_SUBTOTAL"),
                        Map.of("mode", "DINE_IN"),
                        null);
        return gateway.call("ticket", turn, List.of(), List.of(), ignored -> {});
    }

    @Test
    void propagatesKnownClaimErrorsButNeverForwardsUntrustedDetails() {
        for (var entry :
                Map.of("DATA_CHANGED", 409, "SESSION_REVOKED", 401, "SOURCE_NOT_PERMITTED", 403)
                        .entrySet()) {
            status = entry.getValue();
            body =
                    new ObjectMapper()
                            .valueToTree(Map.of("code", entry.getKey(), "detail", "private"))
                            .toString();
            assertThatThrownBy(this::call)
                    .isInstanceOfSatisfying(
                            BizException.class,
                            error -> {
                                assertThat(error.code()).isEqualTo(entry.getKey());
                                assertThat(error.status()).isEqualTo(status);
                                assertThat(error.getMessage()).doesNotContain("private");
                            });
        }
        status = 409;
        body = new ObjectMapper().valueToTree(Map.of("code", "untrusted")).toString();
        assertThatThrownBy(this::call)
                .isInstanceOfSatisfying(
                        BizException.class,
                        error -> assertThat(error.code()).isEqualTo("AI_TEMPORARILY_UNAVAILABLE"));
    }

    @Test
    void retainsActualUsageButRejectsNegativeAndOverflowReceipts() {
        String result =
                """
            event: result
            data: {"requestId":"ticket","seq":1,"id":"demo","quantity":1,"reason":"value","model":"sample","truncated":false,"usage":{"inputTokens":6150,"outputTokens":1200}}

            """;
        body = result;
        assertThat(call().input()).isEqualTo(6150);
        for (String invalid : List.of("-1", "2147483648", "0.5")) {
            body = result.replace("6150", invalid);
            assertThatThrownBy(this::call)
                    .isInstanceOfSatisfying(
                            BizException.class,
                            error -> assertThat(error.code()).isEqualTo("INVALID_MODEL_OUTPUT"));
        }
    }

    @Test
    void requiresTrustedOriginsAndNeverSilentlyDropsACancellationTarget() {
        for (String invalid :
                List.of(
                        "ftp://ai",
                        "https://name:pass@api",
                        "http://ai/path",
                        "https://ai?token=bad",
                        "https://ai#fragment",
                        "https://ai:99999",
                        "https://ai:0",
                        "http://one,http://two,http://three,http://four,http://five")) {
            assertThatThrownBy(
                            () ->
                                    new AiGateway(
                                            "http://api",
                                            "a".repeat(40),
                                            "b".repeat(40),
                                            "mock",
                                            invalid,
                                            new ObjectMapper()))
                    .isInstanceOf(IllegalStateException.class);
        }
        assertThatThrownBy(
                        () ->
                                new AiGateway(
                                        "http://ai/path",
                                        "a".repeat(40),
                                        "b".repeat(40),
                                        "mock",
                                        "",
                                        new ObjectMapper()))
                .isInstanceOf(IllegalStateException.class);
    }
}
