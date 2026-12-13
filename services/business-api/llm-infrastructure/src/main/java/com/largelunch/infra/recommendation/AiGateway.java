package com.largelunch.infra.recommendation;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.recommendation.Turn;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.function.Consumer;
import org.slf4j.MDC;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class AiGateway {
    private final RestClient client;
    private final RestClient control;
    private final List<RestClient> peers;
    private final ObjectMapper json;
    private final String provider;

    public AiGateway(
            @Value("${AI_BASE_URL:http://127.0.0.1:8000}") String url,
            @Value("${JAVA_TO_AI_TOKEN}") String token,
            @Value("${AI_TO_JAVA_TOKEN}") String incoming,
            @Value("${AI_PROVIDER:mock}") String provider,
            @Value("${AI_CONTROL_URLS:}") String peerUrls,
            ObjectMapper json) {
        if (token.length() < 32
                || token.equals(incoming)
                || !Set.of("mock", "openai").contains(provider))
            throw new IllegalStateException("Invalid AI service configuration");
        this.provider = provider;
        this.json = json;
        this.client = client(url, token, 70000);
        this.control = client(url, token, 3000);
        this.peers =
                java.util.stream.Stream.concat(
                                java.util.stream.Stream.of(url), Arrays.stream(peerUrls.split(",")))
                        .map(String::trim)
                        .filter(s -> !s.isBlank())
                        .distinct()
                        .limit(5)
                        .map(s -> client(s, token, 2000))
                        .toList();
    }

    private RestClient client(String url, String token, int timeout) {
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(3000);
        factory.setReadTimeout(timeout);
        return RestClient.builder()
                .baseUrl(url)
                .requestFactory(factory)
                .defaultHeaders(headers -> headers.setBearerAuth(token))
                .defaultRequest(
                        req -> {
                            String id = MDC.get("request_id");
                            if (id != null) req.header("X-Request-Id", id);
                        })
                .build();
    }

    public String provider() {
        return provider;
    }

    public boolean external() {
        return !"mock".equals(provider);
    }

    public JsonNode agents() {
        try {
            var registry = control.get().uri("/internal/v1/agents").retrieve().body(JsonNode.class);
            if (registry == null || !provider.equals(registry.path("provider").asText()))
                throw unavailable();
            return registry;
        } catch (RestClientException ex) {
            throw unavailable();
        }
    }

    public void cancel(String id) {
        for (var peer : peers) {
            try {
                peer.post()
                        .uri("/internal/v1/ai-requests/{id}/cancel", id)
                        .retrieve()
                        .toBodilessEntity();
            } catch (RestClientException ignored) {
                // Terminal state is durable. An unknown charge remains reserved until usage
                // arrives.
            }
        }
    }

    public record Choice(
            String id,
            int quantity,
            String reason,
            String model,
            boolean truncated,
            int input,
            int output) {}

    public Choice call(
            String id,
            Turn turn,
            List<Candidate> candidates,
            List<String> context,
            Consumer<String> progress) {
        var items =
                candidates.stream()
                        .map(
                                c ->
                                        Map.of(
                                                "id",
                                                c.priceId(),
                                                "cents",
                                                c.priceCents(),
                                                "name",
                                                c.dishName(),
                                                "externalAllowed",
                                                external()))
                        .toList();
        boolean overview = "overview".equals(turn.task());
        var body =
                Map.of(
                        "requestId",
                        id,
                        "provider",
                        provider,
                        "task",
                        turn.task(),
                        "message",
                        overview ? "overview" : turn.message(),
                        "budgetCents",
                        turn.budget().cents(),
                        "candidates",
                        items,
                        "history",
                        overview ? List.of() : context);
        try {
            return client.post()
                    .uri("/internal/v1/recommendations/stream")
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.TEXT_EVENT_STREAM)
                    .body(body)
                    .exchange(
                            (request, response) -> {
                                if (response.getStatusCode().value() == 422) throw Turn.invalid();
                                if (!response.getStatusCode().is2xxSuccessful())
                                    throw unavailable();
                                try (var reader =
                                        new BufferedReader(
                                                new InputStreamReader(
                                                        response.getBody(),
                                                        StandardCharsets.UTF_8))) {
                                    String event = "";
                                    int last = 0;
                                    for (String line; (line = reader.readLine()) != null; ) {
                                        if (line.startsWith("event:"))
                                            event = line.substring(6).trim();
                                        if (!line.startsWith("data:")) continue;
                                        var data = json.readTree(line.substring(5));
                                        if (!id.equals(data.path("requestId").asText())
                                                || data.path("seq").asInt() <= last)
                                            throw Turn.invalidOutput();
                                        last = data.path("seq").asInt();
                                        switch (event) {
                                            case "status" ->
                                                    progress.accept("Comparing menu options");
                                            case "result" -> {
                                                var usage = data.path("usage");
                                                if (!data.path("quantity").isInt()
                                                        || !usage.path("inputTokens").isInt()
                                                        || !usage.path("outputTokens").isInt())
                                                    throw Turn.invalidOutput();
                                                return new Choice(
                                                        data.path("id").asText(),
                                                        data.path("quantity").asInt(),
                                                        data.path("reason").asText(),
                                                        data.path("model").asText(),
                                                        data.path("truncated").asBoolean(),
                                                        usage.path("inputTokens").asInt(),
                                                        usage.path("outputTokens").asInt());
                                            }
                                            case "error" ->
                                                    throw switch (data.path("code").asText()) {
                                                        case "PROVIDER_TIMEOUT" ->
                                                                new BizException(
                                                                        504,
                                                                        "PROVIDER_TIMEOUT",
                                                                        "Model deadline reached");
                                                        case "INVALID_MODEL_OUTPUT" ->
                                                                Turn.invalidOutput();
                                                        case "CANCELLED" ->
                                                                new BizException(
                                                                        409,
                                                                        "CANCELLED",
                                                                        "Cancelled");
                                                        default -> unavailable();
                                                    };
                                        }
                                    }
                                }
                                throw unavailable();
                            });
        } catch (RestClientException ex) {
            throw unavailable();
        }
    }

    private static BizException unavailable() {
        return new BizException(503, "AI_TEMPORARILY_UNAVAILABLE", "AI service unavailable");
    }
}
