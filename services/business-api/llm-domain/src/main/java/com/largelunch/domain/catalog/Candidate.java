package com.largelunch.domain.catalog;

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
        int priceCents) {}
