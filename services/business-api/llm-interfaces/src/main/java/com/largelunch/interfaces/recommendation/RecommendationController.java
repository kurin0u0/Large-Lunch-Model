package com.largelunch.interfaces.recommendation;

import com.fasterxml.jackson.annotation.JsonAlias;
import com.fasterxml.jackson.databind.JsonNode;
import com.largelunch.app.recommendation.RecommendationService;
import com.largelunch.common.api.ApiResult;
import com.largelunch.domain.recommendation.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import org.springframework.http.MediaType;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@RestController
@RequestMapping("/api/v1")
public class RecommendationController {
    private final RecommendationService service;
    private final StreamDispatcher streams;

    public RecommendationController(RecommendationService service, StreamDispatcher streams) {
        this.service = service;
        this.streams = streams;
    }

    public record CreateConversation(@Size(max = 120) String title) {}

    public record Command(
            @NotBlank @JsonAlias("conversation_id") String conversationId,
            @NotNull @PositiveOrZero @JsonAlias("expected_conversation_version")
                    Long expectedConversationVersion,
            @NotBlank String message,
            @NotNull Turn.Budget budget,
            @NotNull Map<String, String> filters,
            @JsonAlias("turnstile_token") String turnstileToken,
            String task) {}

    private long user(Authentication auth) {
        return Long.parseLong(auth.getName());
    }

    @GetMapping("/agents")
    public ApiResult<JsonNode> agents() {
        return ApiResult.ok(service.agents());
    }

    @GetMapping("/me/ai-usage")
    public ApiResult<Map<String, Object>> usage(Authentication auth) {
        return ApiResult.ok(service.usage(user(auth)));
    }

    @PostMapping("/conversations")
    public ApiResult<Conversation> create(
            Authentication auth, @Valid @RequestBody CreateConversation body) {
        return ApiResult.ok(
                service.create(user(auth), body.title() == null ? "Lunch" : body.title()));
    }

    @GetMapping("/conversations")
    public ApiResult<List<Conversation>> list(
            Authentication auth,
            @RequestParam(defaultValue = "") String cursor,
            @RequestParam(defaultValue = "20") int limit) {
        return ApiResult.ok(service.list(user(auth), cursor, limit));
    }

    @GetMapping("/conversations/{id}")
    public ApiResult<Map<String, Object>> detail(
            Authentication auth,
            @PathVariable String id,
            @RequestParam(defaultValue = "9223372036854775807") long before) {
        return ApiResult.ok(service.detail(user(auth), id, before));
    }

    @PostMapping(value = "/recommendations/stream", consumes = MediaType.APPLICATION_JSON_VALUE)
    @io.swagger.v3.oas.annotations.responses.ApiResponse(
            responseCode = "200",
            description = "SSE status, delta, result or error, then done",
            content =
                    @io.swagger.v3.oas.annotations.media.Content(
                            mediaType = "text/event-stream",
                            schema = @io.swagger.v3.oas.annotations.media.Schema(type = "string")))
    public SseEmitter stream(
            Authentication auth,
            @RequestHeader("Idempotency-Key") String key,
            @Valid @RequestBody Command cmd) {
        var actor = new Actor(user(auth), (String) auth.getDetails());
        var turn =
                new Turn(
                        cmd.conversationId(),
                        cmd.expectedConversationVersion(),
                        cmd.message(),
                        cmd.budget(),
                        cmd.filters(),
                        cmd.task());
        return streams.start(service.prepare(actor, key, turn, cmd.turnstileToken()));
    }

    @GetMapping("/recommendations/{id}")
    public ApiResult<RequestStatus> status(Authentication auth, @PathVariable String id) {
        return ApiResult.ok(service.status(user(auth), id));
    }

    @PostMapping("/recommendations/{id}/cancel")
    public ApiResult<RequestStatus> cancel(Authentication auth, @PathVariable String id) {
        return ApiResult.ok(service.cancel(user(auth), id));
    }
}
