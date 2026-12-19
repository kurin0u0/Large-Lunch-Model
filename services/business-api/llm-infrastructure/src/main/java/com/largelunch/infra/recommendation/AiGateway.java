package com.largelunch.infra.recommendation;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.github.benmanes.caffeine.cache.Cache;
import com.github.benmanes.caffeine.cache.Caffeine;
import com.github.benmanes.caffeine.cache.Expiry;
import com.github.benmanes.caffeine.cache.Ticker;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.recommendation.Turn;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URI;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.*;
import java.util.function.Consumer;
import org.slf4j.MDC;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.ClientHttpResponse;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpServerErrorException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class AiGateway {
    // HttpURLConnection can discard a 401 JSON body for streamed POSTs. Preserve the
    // upstream business code and never redirect service credentials to another origin.
    private final HttpClient transport =
            HttpClient.newBuilder()
                    .connectTimeout(Duration.ofSeconds(3))
                    .followRedirects(HttpClient.Redirect.NEVER)
                    .version(HttpClient.Version.HTTP_1_1)
                    .build();
    private final RestClient client;
    private final RestClient control;
    private final List<RestClient> peers;
    private final ObjectMapper json;
    private final String provider;

    private final Cache<String, Optional<JsonNode>> registries;
    private final Cache<String, JsonNode> lastGoodRegistry;

    @Autowired
    public AiGateway(
            @Value("${AI_BASE_URL:http://127.0.0.1:8000}") String url,
            @Value("${JAVA_TO_AI_TOKEN}") String token,
            @Value("${AI_TO_JAVA_TOKEN}") String incoming,
            @Value("${AI_PROVIDER:mock}") String provider,
            @Value("${AI_CONTROL_URLS:}") String peerUrls,
            ObjectMapper json) {
        this(url, token, incoming, provider, peerUrls, json, Ticker.systemTicker());
    }

    AiGateway(
            String url,
            String token,
            String incoming,
            String provider,
            String peerUrls,
            ObjectMapper json,
            Ticker ticker) {
        if (token.length() < 32
                || token.equals(incoming)
                || !Set.of("mock", "openai").contains(provider))
            throw new IllegalStateException("Invalid AI service configuration");
        this.provider = provider;
        this.json = json;
        url = origin(url);
        this.client = client(url, token, 70000);
        this.control = client(url, token, 3000);
        // Separate the retry interval from the hard deadline on the last successful response.
        this.registries =
                Caffeine.newBuilder()
                        .ticker(ticker)
                        .maximumSize(1)
                        .expireAfter(
                                Expiry.<String, Optional<JsonNode>>writing(
                                        (key, value) ->
                                                Duration.ofSeconds(value.isPresent() ? 60 : 5)))
                        .build();
        this.lastGoodRegistry =
                Caffeine.newBuilder()
                        .ticker(ticker)
                        .maximumSize(1)
                        .expireAfterWrite(Duration.ofMinutes(5))
                        .build();
        Set<String> targets = new LinkedHashSet<>();
        targets.add(url);
        if (!peerUrls.isBlank()) {
            for (String peer : peerUrls.split(",", -1)) targets.add(origin(peer.trim()));
        }
        if (targets.size() > 5)
            throw new IllegalStateException("At most five AI service origins are supported");
        this.peers = targets.stream().map(target -> client(target, token, 2000)).toList();
    }

    // An internal bearer token may only be sent to explicitly configured service origins.
    private static String origin(String raw) {
        try {
            var uri = URI.create(raw);
            if (uri.getHost() != null
                    && uri.getScheme() != null
                    && Set.of("http", "https").contains(uri.getScheme())
                    && uri.getRawUserInfo() == null
                    && uri.getRawQuery() == null
                    && uri.getRawFragment() == null
                    && Set.of("", "/").contains(uri.getRawPath())
                    && !uri.getRawAuthority().endsWith(":")
                    && uri.getPort() != 0
                    && uri.getPort() <= 65535) {
                return uri.getScheme() + "://" + uri.getRawAuthority().toLowerCase(Locale.ROOT);
            }
        } catch (IllegalArgumentException invalid) {
            // Avoid including a potentially sensitive malformed URL in the startup error.
        }
        throw new IllegalStateException("AI_BASE_URL and AI_CONTROL_URLS must be HTTP(S) origins");
    }

    private RestClient client(String url, String token, int timeout) {
        var factory = new JdkClientHttpRequestFactory(transport);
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
        // One load per gateway, regardless of how many anonymous requests arrive together.
        return registries
                .get(provider, ignored -> loadRegistry())
                .or(() -> Optional.ofNullable(lastGoodRegistry.getIfPresent(provider)))
                .orElseThrow(AiGateway::unavailable)
                .deepCopy();
    }

    private Optional<JsonNode> loadRegistry() {
        try {
            var data = control.get().uri("/internal/v1/agents").retrieve().body(JsonNode.class);
            if (data instanceof ObjectNode registry
                    && provider.equals(registry.path("provider").textValue())
                    && validMetadata(registry.path("model"))
                    && validMetadata(registry.path("persona"))
                    && validMetadata(registry.path("skill"))
                    && registry.path("capabilities").isArray()
                    && registry.path("capabilities").size() <= 32
                    && registry.path("capabilities")
                            .valueStream()
                            .allMatch(AiGateway::validMetadata)) {
                registry.retain("provider", "model", "persona", "skill", "capabilities");
                lastGoodRegistry.put(provider, registry);
                return Optional.of(registry);
            }
        } catch (HttpServerErrorException | ResourceAccessException transientFailure) {
            return Optional.empty();
        } catch (RestClientException invalidResponse) {
            // Credentials or registry schema may have changed. Do not mask these errors.
        }
        lastGoodRegistry.invalidate(provider);
        return Optional.empty();
    }

    private static boolean validMetadata(JsonNode node) {
        return node.isTextual() && !node.textValue().isBlank() && node.textValue().length() <= 96;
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
                                if (!response.getStatusCode().is2xxSuccessful())
                                    throw upstreamError(response);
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
                                                        || !usage.path("outputTokens").isInt()
                                                        || usage.path("inputTokens").intValue() < 0
                                                        || usage.path("outputTokens").intValue()
                                                                < 0) throw Turn.invalidOutput();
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

    private BizException upstreamError(ClientHttpResponse response) throws IOException {
        int status = response.getStatusCode().value();
        if (status == 422) return Turn.invalid();
        if (status == 401 || status == 403 || status == 409 || status == 503) {
            // Only preserve agreed status/code pairs, never arbitrary remote messages.
            JsonNode error = json.readTree(response.getBody().readNBytes(4096));
            if (error != null) {
                String code = error.path("code").asText();
                return switch (status + ":" + code) {
                    case "409:DATA_CHANGED" ->
                            new BizException(status, code, "Menu or source permission changed");
                    case "401:SESSION_REVOKED" ->
                            new BizException(status, code, "Session no longer active");
                    case "403:SOURCE_NOT_PERMITTED" ->
                            new BizException(status, code, "Source not permitted");
                    case "503:AI_CAPACITY_EXHAUSTED" ->
                            new BizException(status, code, "AI capacity exhausted");
                    default -> unavailable();
                };
            }
        }
        return unavailable();
    }

    private static BizException unavailable() {
        return new BizException(503, "AI_TEMPORARILY_UNAVAILABLE", "AI service unavailable");
    }
}
