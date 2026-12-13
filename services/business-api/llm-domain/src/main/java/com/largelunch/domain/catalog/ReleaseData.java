package com.largelunch.domain.catalog;

import java.time.Instant;
import java.util.List;

public final class ReleaseData {
    private ReleaseData() {}

    public record NewRelease(
            String releaseId,
            String snapshotHash,
            String rulesVersion,
            int expectedRestaurants,
            int expectedOffers) {}

    public record Chunk(
            int index, List<CatalogData.Venue> restaurants, List<CatalogData.Offer> offers) {}

    public record Release(
            NewRelease source, String status, String manifestHash, boolean synthetic) {}

    public record Review(String manifestHash, boolean approved, String note) {}

    public record Check(String manifestHash) {}

    public record Policy(
            long expectedRevision,
            String storageAllowed,
            String displayAllowed,
            String llmProcessingAllowed,
            Instant expiresAt,
            String evidenceRef) {}

    public record Verification(
            String releaseId,
            String dishId,
            String variantKey,
            String attrKey,
            String verifiedValue,
            String evidenceRef) {}
}
