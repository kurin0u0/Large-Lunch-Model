package com.largelunch.interfaces.recommendation;

import com.largelunch.app.recommendation.ReconciliationService;
import com.largelunch.common.api.ApiResult;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import java.util.List;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/admin/ai-requests")
@PreAuthorize("hasRole('ADMIN')")
public class ReconciliationController {
    private final ReconciliationService service;

    public ReconciliationController(ReconciliationService service) {
        this.service = service;
    }

    public record Receipt(
            @NotNull @Pattern(regexp = "[A-Za-z0-9._:-]{1,128}") String evidenceRef,
            @NotNull Integer inputTokens,
            @NotNull Integer outputTokens) {}

    @GetMapping("/unsettled")
    public ApiResult<List<String>> pending() {
        return ApiResult.ok(service.pending());
    }

    @PostMapping("/{id}/reconcile")
    public ApiResult<Void> settle(
            Authentication actor, @PathVariable String id, @Valid @RequestBody Receipt receipt) {
        service.resolve(
                Long.parseLong(actor.getName()),
                id,
                receipt.evidenceRef(),
                receipt.inputTokens(),
                receipt.outputTokens());
        return ApiResult.ok(null);
    }
}
