package com.largelunch.domain.catalog;

import java.util.List;

/** Frozen reference selected by Java, never reconstructed from model-supplied facts. */
public record Candidate(
        long catalogRevision,
        String priceId,
        String dishId,
        String variantKey,
        String restaurantId,
        String dishName,
        String restaurantName,
        String channel,
        String mode,
        int priceCents,
        List<String> warnings,
        long verificationRevision) {
    public Candidate {
        warnings = List.copyOf(warnings);
    }

    public record Pool(List<Candidate> items, boolean missingVerification) {
        public Pool {
            items = List.copyOf(items);
        }

        public String emptyReason() {
            return missingVerification ? "STRICT_NO_VERIFIED_DATA" : "NO_CANDIDATES";
        }
    }
}
