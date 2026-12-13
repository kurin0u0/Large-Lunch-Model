package com.largelunch.domain.catalog;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class CatalogData {
    private CatalogData() {}

    public static final List<String> ALLERGENS =
            List.of(
                    "peanut",
                    "tree_nut",
                    "milk",
                    "egg",
                    "sesame",
                    "fish",
                    "crustacea",
                    "mollusc",
                    "soy",
                    "lupin",
                    "wheat",
                    "gluten");
    public static final List<String> PROTEINS =
            List.of("pork", "beef", "chicken", "lamb_goat", "seafood", "other_poultry");
    public static final List<String> DIETS = List.of("vegetarian", "vegan", "halal", "gluten_free");
    public static final List<String> SPICE = List.of("NONE", "MILD", "MEDIUM", "HOT");
    public static final List<String> PORTIONS =
            List.of("SINGLE", "SHARED_MULTI", "CATERING", "UNKNOWN");
    public static final List<String> CUISINES =
            List.of(
                    "CHINESE",
                    "JAPANESE",
                    "KOREAN",
                    "THAI",
                    "VIETNAMESE",
                    "INDONESIAN",
                    "MALAYSIAN",
                    "SOUTH_ASIAN",
                    "MIDDLE_EASTERN",
                    "ITALIAN",
                    "WESTERN_FAST",
                    "PUB_AUSTRALIAN",
                    "MEXICAN",
                    "UNKNOWN");
    public static final List<String> SUB_CUISINES =
            List.of(
                    "SICHUAN",
                    "HUNAN",
                    "CANTONESE",
                    "NORTHWEST_XINJIANG",
                    "DONGBEI_NORTHERN",
                    "TAIWANESE_JIANGNAN",
                    "CHINESE_GENERAL");
    public static final List<String> DISH_TYPES =
            List.of(
                    "NOODLES",
                    "RICE_BOWL",
                    "STIR_FRY_MAIN",
                    "SOUP_STEW",
                    "HOTPOT_MALATANG_ODEN",
                    "BBQ_GRILL_SKEWER",
                    "CURRY",
                    "SUSHI_SASHIMI",
                    "BURGER_SANDWICH_WRAP",
                    "PIZZA_PASTA",
                    "DIM_SUM_DUMPLING",
                    "APPETIZER_SNACK",
                    "SALAD_LIGHT",
                    "SET_COMBO",
                    "DESSERT",
                    "BEVERAGE",
                    "ADDON_SIDE",
                    "OTHER");
    public static final Set<String> MODES = Set.of("DINE_IN", "DELIVERY");

    public record Window(int day, int start, int end) {}

    public record Venue(
            String restaurantId,
            String name,
            String nameZh,
            String nameEn,
            String area,
            String address,
            Double latitude,
            Double longitude,
            String venueType,
            String cuisine,
            String subCuisine,
            Boolean servesLunch,
            String budgetTier,
            BigDecimal rating,
            String mapsUrl,
            String deliveryUrl,
            boolean dineIn,
            boolean delivery,
            Instant observedAt,
            List<Window> windows,
            String dineInMedian,
            String deliveryMedian,
            String deliveryFee,
            Instant feeObservedAt) {
        public boolean supports(String mode) {
            return switch (mode) {
                case "DELIVERY" -> delivery && deliveryUrl != null;
                case "DINE_IN" -> dineIn;
                default -> true;
            };
        }
    }

    public record Offer(
            String priceId,
            String restaurantId,
            String dishId,
            String dishName,
            String nameZh,
            String nameEn,
            String description,
            String dishType,
            String variantKey,
            String variantLabel,
            String channel,
            Integer priceCents,
            String priceStatus,
            String condition,
            String evidence,
            Instant observedAt,
            Map<String, String> facets,
            String spiceLevel,
            String portion,
            boolean conflict,
            BigDecimal wilsonScore) {
        public String mode() {
            return "UBER_EATS".equals(channel) ? "DELIVERY" : "DINE_IN";
        }

        public Instant freshUntil() {
            if (!"OBSERVED".equals(evidence)) {
                return null;
            }
            return observedAt.plusSeconds("UBER_EATS".equals(channel) ? 86400 : 7 * 86400);
        }

        public String freshness(Instant now) {
            return freshUntil() == null || now.isBefore(observedAt)
                    ? "UNKNOWN"
                    : now.isBefore(freshUntil()) ? "FRESH" : "STALE";
        }

        public Integer eligibleFrom() {
            return switch (condition) {
                case "STANDARD", "GUEST", "BEFORE_4PM" -> 0;
                case "AFTER_4PM" -> 960;
                default -> null;
            };
        }

        public Integer eligibleUntil() {
            return switch (condition) {
                case "STANDARD", "GUEST", "AFTER_4PM" -> 1440;
                case "BEFORE_4PM" -> 960;
                default -> null;
            };
        }
    }
}
