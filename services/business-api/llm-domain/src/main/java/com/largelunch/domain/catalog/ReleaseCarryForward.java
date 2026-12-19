package com.largelunch.domain.catalog;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Objects;
import java.util.Set;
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
 *       CONFIRMED_ABSENT} for allergens/proteins or {@code CONFIRMED_PRESENT} and {@code
 *       OPTION_AVAILABLE} for dietary certs). New contradictory evidence counts separately for each
 *       ingredient, even when another ingredient already carried a higher risk.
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
        return fingerprint(offers, true);
    }

    private static String fingerprint(List<CatalogData.Offer> offers, boolean includeRestaurant) {
        String joined =
                offers.stream()
                        .map(
                                o ->
                                        (includeRestaurant ? frame(o.restaurantId()) + "|" : "")
                                                + canonicalOfferContent(o))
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
        String prevFp = contentFingerprint(prevOffers);
        // V10 stored fingerprints omitted restaurantId. Match that legacy encoding only
        // against the actual previous release, then compare the full identities and upgrade.
        if (!prevFp.equals(contentFingerprint(nextOffers))
                || (storedPrevFingerprint != null
                        && !storedPrevFingerprint.isBlank()
                        && !storedPrevFingerprint.equals(prevFp)
                        && !storedPrevFingerprint.equals(fingerprint(prevOffers, false)))) {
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
        if ("CONFIRMED_ABSENT".equals(verifiedValue)
                && (attrKey.startsWith("allergen_") || attrKey.startsWith("protein_"))) {
            return increased(attrKey, prevOffers, nextOffers);
        }
        if (!attrKey.startsWith("cert_")
                || !Set.of("CONFIRMED_PRESENT", "OPTION_AVAILABLE").contains(verifiedValue))
            return false;
        if (increased(attrKey, prevOffers, nextOffers)) return true;
        return switch (attrKey) {
            case "cert_halal" -> increased("protein_pork", prevOffers, nextOffers);
            case "cert_gluten_free" ->
                    increased("allergen_gluten", prevOffers, nextOffers)
                            || increased("allergen_wheat", prevOffers, nextOffers);
            case "cert_vegan", "cert_vegetarian" ->
                    CatalogData.PROTEINS.stream()
                                    .anyMatch(
                                            k -> increased("protein_" + k, prevOffers, nextOffers))
                            || List.of("fish", "crustacea", "mollusc").stream()
                                    .anyMatch(
                                            k -> increased("allergen_" + k, prevOffers, nextOffers))
                            || ("cert_vegan".equals(attrKey)
                                    && (increased("allergen_egg", prevOffers, nextOffers)
                                            || increased("allergen_milk", prevOffers, nextOffers)));
            default -> false;
        };
    }

    private static boolean increased(
            String key, List<CatalogData.Offer> previous, List<CatalogData.Offer> next) {
        return maxRisk(key, next) > maxRisk(key, previous);
    }

    private static int maxRisk(String key, List<CatalogData.Offer> offers) {
        int max = 0;
        for (var offer : offers) {
            String value = offer.facets().getOrDefault(key, "UNKNOWN");
            if (key.startsWith("cert_")) {
                if ("CONFIRMED_ABSENT".equals(value)) return 2;
            } else if ("PRESENT".equals(value) || "CONFIRMED_PRESENT".equals(value)) {
                return 2;
            } else if ("LIKELY_PRESENT".equals(value)) max = 1;
        }
        return max;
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
