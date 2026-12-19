package com.largelunch.domain.catalog;

import static com.largelunch.domain.catalog.CatalogData.*;

import com.largelunch.common.error.BizException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Only validated attributes reach JSON paths. No request-provided SQL identifiers. */
public record CatalogQuery(
        String q,
        String mode,
        String restaurantId,
        List<String> area,
        List<String> cuisine,
        List<String> subCuisine,
        List<String> venueType,
        List<String> budgetTier,
        Boolean servesLunch,
        boolean openOnly,
        ZonedDateTime openAt,
        String sort,
        Double lat,
        Double lng,
        Integer radiusMeters,
        List<String> excludeRestaurants,
        List<String> dishType,
        String portion,
        List<String> spices,
        List<String> proteins,
        List<String> allergens,
        List<String> diet,
        boolean strict,
        Integer maxCents,
        boolean recommendation,
        int limit,
        Cursor cursor) {

    private static final ZoneId SYDNEY = ZoneId.of("Australia/Sydney");
    private static final Set<String> KEYS =
            Set.of(
                    "q",
                    "mode",
                    "restaurantId",
                    "area",
                    "cuisine",
                    "subCuisine",
                    "venueType",
                    "budgetTier",
                    "servesLunch",
                    "openOnly",
                    "openAt",
                    "sort",
                    "near",
                    "radiusMeters",
                    "excludeRestaurants",
                    "dishType",
                    "portion",
                    "spiceMax",
                    "excludeProteins",
                    "allergens",
                    "diet",
                    "allergenMode",
                    "maxPrice",
                    "limit",
                    "cursor",
                    "channel");

    public record Cursor(long revision, String lastId, int price) {
        public String encode() {
            String data = revision + ":" + lastId + ":" + price;
            return Base64.getUrlEncoder()
                    .withoutPadding()
                    .encodeToString(data.getBytes(StandardCharsets.UTF_8));
        }

        static Cursor parse(String raw) {
            if (raw == null) return null;
            if (raw.length() > 200) throw invalid();
            String[] parts =
                    new String(Base64.getUrlDecoder().decode(raw), StandardCharsets.UTF_8)
                            .split(":", -1);
            if (parts.length != 3 || !parts[1].matches("[\\w-]{1,64}")) throw invalid();
            return new Cursor(Long.parseLong(parts[0]), parts[1], Integer.parseInt(parts[2]));
        }
    }

    public static CatalogQuery parse(
            Map<String, String> filters,
            boolean recommendation,
            boolean restaurantList,
            Instant now) {
        try {
            if (!KEYS.containsAll(filters.keySet())
                    || filters.values().stream()
                            .anyMatch(v -> v == null || v.isBlank() || v.length() > 1024))
                throw invalid();
            String mode = upper(filters.getOrDefault("mode", ""));
            if (filters.containsKey("channel")) {
                String fromChannel =
                        switch (upper(filters.get("channel"))) {
                            case "UBER_EATS" -> "DELIVERY";
                            case "GOOGLE_MAPS" -> "DINE_IN";
                            default -> throw invalid();
                        };
                if (!mode.isEmpty() && !mode.equals(fromChannel)) throw invalid();
                mode = fromChannel;
            }
            if ((recommendation || !mode.isEmpty()) && !MODES.contains(mode)) throw invalid();
            String portion = upper(filters.getOrDefault("portion", recommendation ? "SINGLE" : ""));
            String allergenMode = upper(filters.getOrDefault("allergenMode", "EXCLUDE_PRESENT"));
            String sort = filters.getOrDefault("sort", "default");
            String query = filters.getOrDefault("q", "").trim();
            if ((!portion.isEmpty() && !PORTIONS.contains(portion))
                    || query.length() > 120
                    || !Set.of("EXCLUDE_PRESENT", "STRICT").contains(allergenMode)
                    || !(restaurantList
                                    ? Set.of("default", "distance", "rating", "price")
                                    : Set.of("default", "price"))
                            .contains(sort)) throw invalid();
            int limit = Integer.parseInt(filters.getOrDefault("limit", "20"));
            if (limit < 1 || limit > 50) throw invalid();
            Integer max = null;
            if (filters.containsKey("maxPrice")) {
                String amount = filters.get("maxPrice");
                if (!amount.matches("[0-9]{1,7}(\\.[0-9]{1,2})?")) throw invalid();
                max = new BigDecimal(amount).movePointRight(2).intValueExact();
            }
            Double lat = null, lng = null;
            Integer radius = null;
            if (filters.containsKey("near")) {
                String[] point = filters.get("near").split(",", -1);
                if (point.length != 2) throw invalid();
                lat = Double.parseDouble(point[0]);
                lng = Double.parseDouble(point[1]);
                if (!Double.isFinite(lat)
                        || !Double.isFinite(lng)
                        || Math.abs(lat) > 90
                        || Math.abs(lng) > 180) throw invalid();
                if (filters.containsKey("radiusMeters")) {
                    radius = Integer.parseInt(filters.get("radiusMeters"));
                    if (radius < 1 || radius > 100000) throw invalid();
                }
            } else if ("distance".equals(sort) || filters.containsKey("radiusMeters")) {
                throw invalid();
            }
            List<String> spices = List.of();
            if (filters.containsKey("spiceMax")) {
                int idx = SPICE.indexOf(upper(filters.get("spiceMax")));
                if (idx < 0) throw invalid();
                spices = SPICE.subList(0, idx + 1);
            }
            Instant at =
                    filters.containsKey("openAt")
                            ? OffsetDateTime.parse(filters.get("openAt")).toInstant()
                            : now;
            if (recommendation && (filters.containsKey("openAt") || filters.containsKey("cursor")))
                throw invalid();
            return new CatalogQuery(
                    query,
                    mode,
                    filters.get("restaurantId"),
                    csv(filters, "area", null, false),
                    csv(filters, "cuisine", CUISINES, true),
                    csv(filters, "subCuisine", SUB_CUISINES, true),
                    csv(filters, "venueType", null, false),
                    csv(filters, "budgetTier", null, true),
                    bool(filters.get("servesLunch")),
                    Boolean.TRUE.equals(bool(filters.get("openOnly"))),
                    at.atZone(SYDNEY),
                    sort,
                    lat,
                    lng,
                    radius,
                    csv(filters, "excludeRestaurants", null, false),
                    csv(filters, "dishType", DISH_TYPES, true),
                    portion,
                    spices,
                    csv(filters, "excludeProteins", PROTEINS, false),
                    csv(filters, "allergens", ALLERGENS, false),
                    csv(filters, "diet", DIETS, false),
                    "STRICT".equals(allergenMode),
                    max,
                    recommendation,
                    recommendation ? 30 : limit,
                    Cursor.parse(filters.get("cursor")));
        } catch (IllegalArgumentException | ArithmeticException | java.time.DateTimeException e) {
            throw invalid();
        }
    }

    public boolean requiresVerification() {
        return strict && (!allergens.isEmpty() || !proteins.isEmpty() || !diet.isEmpty());
    }

    public boolean hasDishCondition() {
        return maxCents != null
                || !dishType.isEmpty()
                || !portion.isEmpty()
                || !spices.isEmpty()
                || !proteins.isEmpty()
                || !allergens.isEmpty()
                || !diet.isEmpty();
    }

    public Instant requestedTime() {
        return openAt.toInstant();
    }

    public int minute() {
        return openAt.getHour() * 60 + openAt.getMinute();
    }

    private static String upper(String value) {
        return value.toUpperCase(Locale.ROOT);
    }

    private static Boolean bool(String value) {
        if (value == null) return null;
        if (!"true".equals(value) && !"false".equals(value)) throw invalid();
        return Boolean.valueOf(value);
    }

    private static List<String> csv(
            Map<String, String> filters, String key, List<String> allowed, boolean uppercase) {
        if (!filters.containsKey(key)) return List.of();
        List<String> parts =
                Arrays.stream(filters.get(key).split(",", -1))
                        .map(String::trim)
                        .map(s -> uppercase ? upper(s) : s)
                        .distinct()
                        .toList();
        if (parts.size() > 50
                || parts.stream().anyMatch(String::isEmpty)
                || (allowed != null && !allowed.containsAll(parts))) throw invalid();
        return parts;
    }

    public static BizException invalid() {
        return new BizException(400, "VALIDATION_ERROR", "Invalid catalog filters or cursor");
    }
}
