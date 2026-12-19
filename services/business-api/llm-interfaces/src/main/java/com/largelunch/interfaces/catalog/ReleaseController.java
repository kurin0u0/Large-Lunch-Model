package com.largelunch.interfaces.catalog;

import static com.largelunch.domain.catalog.ReleaseData.*;

import com.largelunch.app.catalog.ReleaseService;
import com.largelunch.common.api.ApiResult;
import io.swagger.v3.oas.annotations.media.ArraySchema;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.security.Principal;
import java.util.List;
import java.util.Map;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/admin")
@PreAuthorize("hasAnyRole('ADMIN','OPERATOR','PUBLISHER','REVIEWER')")
public class ReleaseController {
    private static final String IMPORT = "hasAnyRole('ADMIN','OPERATOR')";
    private static final String REVIEW = "hasAnyRole('ADMIN','REVIEWER')";
    private static final String PUBLISH = "hasAnyRole('ADMIN','PUBLISHER')";
    private final ReleaseService service;

    public ReleaseController(ReleaseService service) {
        this.service = service;
    }

    @GetMapping("/source-policies/{channel}")
    public ApiResult<Map<String, Object>> policy(@PathVariable String channel) {
        return ApiResult.ok(service.policyFor(channel));
    }

    @PatchMapping({"/source-policies/{channel}", "/sources/{channel}"})
    @PreAuthorize(IMPORT)
    public ApiResult<Map<String, Object>> update(
            @PathVariable String channel, @RequestBody Policy patch, Principal user) {
        return ApiResult.ok(service.updatePolicy(user.getName(), channel, patch));
    }

    @GetMapping("/catalog-releases")
    public ApiResult<List<Release>> list() {
        return ApiResult.ok(service.list());
    }

    @GetMapping({"/catalog-releases/{id}", "/ingestion/batches/{id}"})
    public ApiResult<Release> find(@PathVariable String id) {
        return ApiResult.ok(service.release(id));
    }

    @PostMapping("/ingestion/batches")
    @PreAuthorize(IMPORT)
    public ApiResult<Release> create(@RequestBody NewRelease metadata, Principal user) {
        return ApiResult.ok(service.create(user.getName(), metadata));
    }

    @PostMapping(value = "/ingestion/batches/{id}/records", consumes = "application/json")
    @PreAuthorize(IMPORT)
    public ApiResult<String> upload(
            @PathVariable String id, HttpServletRequest request, Principal user)
            throws IOException {
        return ApiResult.ok(
                service.append(
                        user.getName(), id, request.getInputStream().readNBytes(512 * 1024 + 1)));
    }

    @PostMapping("/ingestion/batches/{id}/complete")
    @PreAuthorize(IMPORT)
    public ApiResult<Release> complete(
            @PathVariable String id, @RequestBody Check command, Principal user) {
        return ApiResult.ok(service.complete(user.getName(), id, command));
    }

    @PostMapping({"/catalog-releases/{id}/review", "/ingestion/batches/{id}/review"})
    @PreAuthorize(REVIEW)
    public ApiResult<Release> review(
            @PathVariable String id, @RequestBody Review command, Principal user) {
        return ApiResult.ok(service.review(user.getName(), id, command));
    }

    @PostMapping({"/catalog-releases/{id}/publish", "/ingestion/batches/{id}/publish"})
    @PreAuthorize(PUBLISH)
    public ApiResult<Release> publish(@PathVariable String id, Principal user) {
        return ApiResult.ok(service.activate(user.getName(), id, false));
    }

    @PostMapping("/catalog-releases/{id}/rollback")
    @PreAuthorize(PUBLISH)
    public ApiResult<Release> rollback(@PathVariable String id, Principal user) {
        return ApiResult.ok(service.activate(user.getName(), id, true));
    }

    @PostMapping({"/catalog-releases/{id}/withdraw", "/menu-snapshots/{id}/withdraw"})
    @PreAuthorize(PUBLISH)
    public ApiResult<Release> withdraw(@PathVariable String id, Principal user) {
        return ApiResult.ok(service.withdraw(user.getName(), id));
    }

    @GetMapping("/facet-review-queue")
    @PreAuthorize(REVIEW)
    public ApiResult<List<Map<String, Object>>> queue(
            @RequestParam(defaultValue = "0") int offset,
            @RequestParam(defaultValue = "100") int limit) {
        return ApiResult.ok(service.queue(offset, limit));
    }

    @PostMapping("/facet-verifications")
    @PreAuthorize(REVIEW)
    public ApiResult<Boolean> verify(@RequestBody Verification verification, Principal user) {
        service.verify(user.getName(), verification);
        return ApiResult.ok(true);
    }

    @PostMapping("/facet-verifications/batch")
    @PreAuthorize(REVIEW)
    @io.swagger.v3.oas.annotations.parameters.RequestBody(
            required = true,
            description =
                    "Atomic updates for distinct (dishId, variantKey, attrKey) keys of the active release",
            content =
                    @Content(
                            mediaType = "application/json",
                            array =
                                    @ArraySchema(
                                            minItems = 1,
                                            maxItems = 100,
                                            schema = @Schema(implementation = Verification.class))))
    public ApiResult<Boolean> verifyBatch(
            @RequestBody List<Verification> verifications, Principal user) {
        service.verifyBatch(user.getName(), verifications);
        return ApiResult.ok(true);
    }
}
