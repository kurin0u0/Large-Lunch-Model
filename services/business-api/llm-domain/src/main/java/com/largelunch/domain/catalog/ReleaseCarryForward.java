package com.largelunch.domain.catalog;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.stream.Collectors;

/**
 * Pure domain policy for safely carrying human facet verifications forward across catalog releases.
 *
 * <p>A verification on {@code (dish_id, variant_key, attr_key)} is carried forward automatically
 * ONLY when:
 *
 * <ol>
 *   <li>Both variants belong to the same restaurant.
 *   <li>The variant's canonical food-content fingerprint ({@code dishName}, {@code nameZh}, {@code
 *       nameEn}, {@code description}, {@code dishType}, {@code variantLabel}) is identical.
 *   <li>The new release does not introduce a newly flagged {@code conflict=true} state on the
 *       variant.
 *   <li>The new release's auto-mined risk for {@code attrKey} does not escalate strictly above the
 *       previous release's auto-mined risk when the verification claims safety ({@code
 *       CONFIRMED_ABSENT} for allergens/proteins or {@code CONFIRMED_PRESENT} for dietary certs).
 * </ol>
 *
 * <p>Otherwise, the verification is NOT carried forward and is enqueued in {@code
 * facet_reverification_queue} with the exact invalidation reason.
 */
public final class ReleaseCarryForward {
    public static final String REASON_CONTENT_CHANGED = "CONTENT_CHANGED";
    public static final String REASON_NEW_RISK_SIGNAL = "NEW_RISK_SIGNAL";
    public static final String REASON_NEW_CONFLICT = "NEW_CONFLICT";

    private ReleaseCarryForward() {}

    public record Decision(boolean carryForward, String invalidationReason) {}

    public static String contentFingerprint(List<CatalogData.Offer> offers) {
        if (offers == null || offers.isEmpty()) {
            return "";
        }
        String joined =
                offers.stream()
                        .map(ReleaseCarryForward::canonicalOfferContent)
                        .distinct()
                        .sorted()
                        .collect(Collectors.joining("\n"));
        return sha256Hex(joined.getBytes(StandardCharsets.UTF_8));
    }

    public static Decision evaluate(
            String attrKey,
            String verifiedValue,
            String storedPrevFingerprint,
            List<CatalogData.Offer> prevOffers,
            List<CatalogData.Offer> nextOffers) {
        // Dish IDs can be reused. Evidence for another kitchen must not follow the ID.
        if (prevOffers == null
                || prevOffers.isEmpty()
                || nextOffers == null
                || nextOffers.isEmpty()
                || !Objects.equals(
                        prevOffers.getFirst().restaurantId(),
                        nextOffers.getFirst().restaurantId())) {
            return new Decision(false, REASON_CONTENT_CHANGED);
        }
        String nextFp = contentFingerprint(nextOffers);
        String prevFp =
                storedPrevFingerprint != null && !storedPrevFingerprint.isBlank()
                        ? storedPrevFingerprint
                        : contentFingerprint(prevOffers);
        if (prevFp.isEmpty() || !Objects.equals(prevFp, nextFp)) {
            return new Decision(false, REASON_CONTENT_CHANGED);
        }

        boolean prevConflict = prevOffers.stream().anyMatch(CatalogData.Offer::conflict);
        boolean nextConflict = nextOffers.stream().anyMatch(CatalogData.Offer::conflict);
        if (!prevConflict && nextConflict) {
            return new Decision(false, REASON_NEW_CONFLICT);
        }

        if (riskEscalated(attrKey, verifiedValue, prevOffers, nextOffers)) {
            return new Decision(false, REASON_NEW_RISK_SIGNAL);
        }
        return new Decision(true, null);
    }

    private static boolean riskEscalated(
            String attrKey,
            String verifiedValue,
            List<CatalogData.Offer> prevOffers,
            List<CatalogData.Offer> nextOffers) {
        int prevMax = maxRiskRank(attrKey, verifiedValue, prevOffers);
        int nextMax = maxRiskRank(attrKey, verifiedValue, nextOffers);
        return nextMax > prevMax;
    }

    private static int maxRiskRank(
            String attrKey, String verifiedValue, List<CatalogData.Offer> offers) {
        if (offers == null || offers.isEmpty()) {
            return 0;
        }
        int max = 0;
        for (CatalogData.Offer o : offers) {
            Map<String, String> facets = o.facets();
            String autoVal = facets == null ? "UNKNOWN" : facets.getOrDefault(attrKey, "UNKNOWN");
            int rank = riskRank(attrKey, verifiedValue, autoVal);
            if (rank > max) {
                max = rank;
            }
        }
        return max;
    }

    private static int riskRank(String attrKey, String verifiedValue, String autoVal) {
        if (attrKey == null || autoVal == null) {
            return 0;
        }
        if (attrKey.startsWith("allergen_") && "CONFIRMED_ABSENT".equals(verifiedValue)) {
            return switch (autoVal) {
                case "CONFIRMED_PRESENT" -> 2;
                case "LIKELY_PRESENT" -> 1;
                default -> 0;
            };
        }
        if (attrKey.startsWith("protein_") && "CONFIRMED_ABSENT".equals(verifiedValue)) {
            return switch (autoVal) {
                case "PRESENT" -> 2;
                case "LIKELY_PRESENT" -> 1;
                default -> 0;
            };
        }
        if (attrKey.startsWith("cert_") && "CONFIRMED_PRESENT".equals(verifiedValue)) {
            return "CONFIRMED_ABSENT".equals(autoVal) ? 1 : 0;
        }
        return 0;
    }

    private static String canonicalOfferContent(CatalogData.Offer o) {
        return frame(o.dishName())
                + "|"
                + frame(o.nameZh())
                + "|"
                + frame(o.nameEn())
                + "|"
                + frame(o.description())
                + "|"
                + frame(o.dishType())
                + "|"
                + frame(o.variantLabel());
    }

    private static String frame(String value) {
        return value == null ? "-" : value.length() + ":" + value;
    }

    private static String sha256Hex(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
