package com.largelunch.interfaces.recommendation;

import com.largelunch.app.recommendation.RecommendationService;
import com.largelunch.common.api.ApiResult;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/internal/v1/ai-requests")
public class CallbackController {
    private final RecommendationService service;

    public CallbackController(RecommendationService service) {
        this.service = service;
    }

    public record Usage(@NotNull Integer inputTokens, @NotNull Integer outputTokens) {}

    @PostMapping("/{id}/claim")
    public ApiResult<Void> claim(@PathVariable String id) {
        service.claim(id);
        return ApiResult.ok(null);
    }

    @PostMapping("/{id}/usage")
    public ApiResult<Void> usage(@PathVariable String id, @Valid @RequestBody Usage body) {
        service.settle(id, body.inputTokens(), body.outputTokens());
        return ApiResult.ok(null);
    }
}
