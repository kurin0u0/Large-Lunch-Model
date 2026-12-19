package com.largelunch.domain.catalog;

import static com.largelunch.domain.catalog.CatalogData.*;

import com.largelunch.common.error.BizException;
import java.net.URI;
import java.time.Instant;
import java.util.Set;
import java.util.regex.Pattern;

public final class CatalogValidation {
    private static final Set<String> FLAGS = Set.of("ALLOWED", "DENIED", "UNKNOWN");
    private static final Pattern FISH_MASK =
            Pattern.compile(
                    "\\b(?:avocado|inari|kappa|cucumber)\\s+nigiri\\b|鱼香|魚香|\\byu\\s*xiang\\b|"
                            + "\\bfish[- ]?flavou?r(?:ed)?\\b|\\bfish[-\\s]+fragrant\\b|\\bfish[- ]?free\\b|"
                            + "\\bno\\s+fish\\b|\\b(?:vegan|vegetarian)\\s+fish\\b",
                    Pattern.CASE_INSENSITIVE);
    private static final Pattern FISH =
            Pattern.compile(
                    "sashimi|chirashi|nigiri|salmon|\\btuna\\b|\\bfish\\b|刺身|三文鱼|三文魚|金枪鱼|金槍魚|鳗鱼|鰻魚",
                    Pattern.CASE_INSENSITIVE);

    private CatalogValidation() {}

    public static void check(boolean valid) {
        if (!valid)
            throw new BizException(
                    400, "VALIDATION_ERROR", "Invalid catalog record or release metadata");
    }

    public static boolean id(String value) {
        return value != null && value.matches("[a-zA-Z0-9_-]{1,64}");
    }

    public static boolean text(String value, int limit) {
        return value != null && !value.isBlank() && value.length() <= limit;
    }

    public static boolean hash(String value) {
        return value != null && value.matches("[a-f0-9]{64}");
    }

    private static boolean price(String value) {
        return value == null || value.matches("[0-9]{1,7}\\.[0-9]{2}");
    }

    private static boolean url(String value, String host, String path) {
        if (value == null) return true;
        try {
            URI uri = URI.create(value);
            return "https".equals(uri.getScheme())
                    && host.equals(uri.getHost())
                    && uri.getUserInfo() == null
                    && uri.getPort() == -1
                    && uri.normalize().getPath().startsWith(path)
                    && value.length() <= 2048;
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    public static void policy(ReleaseData.Policy p, Instant now) {
        check(
                p != null
                        && text(p.evidenceRef(), 256)
                        && FLAGS.contains(p.storageAllowed())
                        && FLAGS.contains(p.displayAllowed())
                        && FLAGS.contains(p.llmProcessingAllowed()));
        if ("ALLOWED".equals(p.storageAllowed()))
            check(p.expiresAt() != null && p.expiresAt().isAfter(now));
        else
            check(
                    !"ALLOWED".equals(p.displayAllowed())
                            && !"ALLOWED".equals(p.llmProcessingAllowed()));
    }

    public static void venue(Venue v, Instant now) {
        check(
                v != null
                        && id(v.restaurantId())
                        && text(v.name(), 255)
                        && text(v.area(), 64)
                        && v.observedAt() != null
                        && !v.observedAt().isAfter(now)
                        && url(v.mapsUrl(), "www.google.com", "/maps/")
                        && url(v.deliveryUrl(), "www.ubereats.com", "/au/store/")
                        && (!v.delivery() || v.deliveryUrl() != null)
                        && (!v.dineIn() || v.mapsUrl() != null)
                        && price(v.dineInMedian())
                        && price(v.deliveryMedian())
                        && price(v.deliveryFee())
                        && (v.deliveryFee() == null || v.feeObservedAt() != null)
                        && v.cuisine() != null
                        && CUISINES.contains(v.cuisine())
                        && (v.subCuisine() == null
                                || ("CHINESE".equals(v.cuisine())
                                        && SUB_CUISINES.contains(v.subCuisine())))
                        && text(v.venueType(), 32)
                        && text(v.budgetTier(), 32));
        if (v.latitude() != null || v.longitude() != null) {
            check(
                    v.latitude() != null
                            && v.longitude() != null
                            && Math.abs(v.latitude()) <= 90
                            && Math.abs(v.longitude()) <= 180);
        }
        if (v.windows() != null) {
            check(
                    v.windows().size() <= 100
                            && v.windows().stream()
                                    .allMatch(
                                            w ->
                                                    w != null
                                                            && w.day() >= 1
                                                            && w.day() <= 7
                                                            && w.start() >= 0
                                                            && w.start() < w.end()
                                                            && w.end() <= 1440));
        }
    }

    public static void facet(String k, String v, boolean human) {
        check(k != null && v != null);
        if (k.startsWith("allergen_") && ALLERGENS.contains(k.substring(9))) {
            check(
                    Set.of("CONFIRMED_PRESENT", "LIKELY_PRESENT", "UNKNOWN", "CONFIRMED_ABSENT")
                            .contains(v));
        } else if (k.startsWith("cert_") && DIETS.contains(k.substring(5))) {
            check(
                    Set.of("CONFIRMED_PRESENT", "OPTION_AVAILABLE", "UNKNOWN", "CONFIRMED_ABSENT")
                            .contains(v));
        } else if (k.startsWith("protein_") && PROTEINS.contains(k.substring(8))) {
            check(
                    Set.of("PRESENT", "LIKELY_PRESENT", "UNKNOWN").contains(v)
                            || human && "CONFIRMED_ABSENT".equals(v));
        } else check(false);
    }

    public static void offer(Offer o, Instant now) {
        check(
                o != null
                        && id(o.priceId())
                        && id(o.dishId())
                        && id(o.restaurantId())
                        && text(o.dishName(), 512)
                        && text(o.variantKey(), 128)
                        && o.observedAt() != null
                        && !o.observedAt().isAfter(now)
                        && Set.of("GOOGLE_MAPS", "UBER_EATS").contains(o.channel())
                        && DISH_TYPES.contains(o.dishType())
                        && Set.of("VALID", "ZERO_REQUIRES_OPTIONS", "UNPRICED", "OBSCURED_IN_IMAGE")
                                .contains(o.priceStatus())
                        && Set.of(
                                        "STANDARD",
                                        "BEFORE_4PM",
                                        "AFTER_4PM",
                                        "GUEST",
                                        "MEMBER_ONLY",
                                        "PROMO",
                                        "UNKNOWN")
                                .contains(o.condition())
                        && Set.of("INFERRED", "OBSERVED").contains(o.evidence())
                        && (SPICE.contains(o.spiceLevel()) || "UNKNOWN".equals(o.spiceLevel()))
                        && PORTIONS.contains(o.portion())
                        && o.facets() != null
                        && o.facets().size() <= 22);
        if ("VALID".equals(o.priceStatus())) check(o.priceCents() != null && o.priceCents() > 0);
        else check(o.priceCents() == null);
        o.facets().forEach((key, value) -> facet(key, value, false));
        // Apply masks per field so a negation cannot span a name/variant boundary.
        if (java.util.stream.Stream.of(
                        o.dishName(), o.nameZh(), o.nameEn(), o.variantKey(), o.variantLabel())
                .filter(java.util.Objects::nonNull)
                .map(field -> FISH_MASK.matcher(field).replaceAll(" "))
                .anyMatch(field -> FISH.matcher(field).find())) {
            check(
                    Set.of("CONFIRMED_PRESENT", "LIKELY_PRESENT")
                            .contains(o.facets().getOrDefault("allergen_fish", "UNKNOWN")));
        }
        if (!"UNKNOWN".equals(o.facets().getOrDefault("protein_seafood", "UNKNOWN"))) {
            check(
                    Set.of("fish", "crustacea", "mollusc").stream()
                            .anyMatch(
                                    k ->
                                            Set.of("CONFIRMED_PRESENT", "LIKELY_PRESENT")
                                                    .contains(
                                                            o.facets()
                                                                    .getOrDefault(
                                                                            "allergen_" + k,
                                                                            "UNKNOWN"))));
        }
    }
}
