package com.largelunch.catalog;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.largelunch.IntegrationTest;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.catalog.CatalogData.Offer;
import com.largelunch.domain.catalog.CatalogValidation;
import java.time.Instant;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataAccessException;
import org.springframework.test.context.jdbc.Sql;

@Sql("/catalog/demo.sql")
class CatalogSearchTest extends IntegrationTest {
    @Autowired CatalogService catalog;

    @Test
    void anonymousReadAndDietFilters() throws Exception {
        mvc.perform(
                        get("/api/v1/restaurants")
                                .param("near", "-33.92,151.23")
                                .param("sort", "distance"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items[0].distanceMeters").value(0));
        mvc.perform(
                        get("/api/v1/menu-items/search")
                                .param("mode", "dine_in")
                                .param("allergens", "fish")
                                .param("excludeProteins", "pork")
                                .param("maxPrice", "12.00"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items.length()").value(1))
                .andExpect(jsonPath("$.data.items[0].price.amount").value("12.00"))
                .andExpect(jsonPath("$.data.items[0].warnings[0]").value("ALLERGEN_UNKNOWN:fish"));
        assertThat(catalog.items(Map.of("q", "Sashimi", "allergens", "fish"), null).items())
                .isEmpty();
        assertThat(catalog.items(Map.of("q", "Yellow", "excludeProteins", "pork"), null).items())
                .hasSize(2);
        assertThat(
                        catalog.items(Map.of("allergenMode", "STRICT", "allergens", "peanut"), null)
                                .emptyReason())
                .isEqualTo("STRICT_NO_VERIFIED_DATA");
        assertThat(
                        catalog.restaurants(Map.of("maxPrice", "14", "dishType", "SUSHI_SASHIMI"))
                                .items())
                .isEmpty();
        assertThat(
                        catalog.restaurants(Map.of("maxPrice", "18", "dishType", "SUSHI_SASHIMI"))
                                .items())
                .hasSize(1);
        assertThatThrownBy(() -> catalog.items(Map.of("allergens", "peanut'"), null))
                .isInstanceOf(BizException.class);
        assertThatThrownBy(() -> catalog.items(Map.of("maxPrice", "12.001"), null))
                .isInstanceOf(BizException.class);
    }

    @Test
    void versionedCandidatesAndPagination() {
        var filters = Map.of("mode", "DELIVERY", "maxPrice", "12.00", "area", "sydney_kingsford");
        Candidate candidate = catalog.candidates(filters, true).getFirst();
        assertThat(candidate.priceCents()).isEqualTo(1200);
        assertThat(catalog.revalidate(candidate, filters, true)).isTrue();
        var page = catalog.items(Map.of("limit", "1", "sort", "price"), null);
        var next = catalog.items(Map.of("cursor", page.cursor(), "sort", "price"), null);
        assertThat(next.items()).hasSize(3);
        jdbc.update(
                "UPDATE catalog_state SET catalog_revision=catalog_revision+1 WHERE state_id=1");
        assertThat(catalog.revalidate(candidate, filters, true)).isFalse();
        assertThatThrownBy(() -> catalog.items(Map.of("cursor", page.cursor()), null))
                .isInstanceOf(BizException.class);
    }

    @Test
    void unknownOptionsAndPriceWindowBoundary() {
        jdbc.update(
                "UPDATE catalog_offer SET price_status='ZERO_REQUIRES_OPTIONS',price_cents=NULL WHERE release_id='demo' AND channel='UBER_EATS'");
        assertThat(
                        catalog.items(Map.of("mode", "DELIVERY", "maxPrice", "20.00"), null)
                                .emptyReason())
                .isEqualTo("REQUIRED_OPTIONS_UNKNOWN");
        jdbc.update(
                """
                UPDATE catalog_offer SET eligible_until=960,observed_at=UTC_TIMESTAMP()-INTERVAL 1 DAY,
                fresh_until=UTC_TIMESTAMP()+INTERVAL 1 DAY WHERE release_id='demo' AND channel='GOOGLE_MAPS'
                """);
        String today = java.time.LocalDate.now(java.time.ZoneId.of("Australia/Sydney")).toString();
        var before =
                java.time.LocalDateTime.parse(today + "T15:59")
                        .atZone(java.time.ZoneId.of("Australia/Sydney"));
        var filters = new java.util.HashMap<>(Map.of("mode", "DINE_IN", "maxPrice", "20.00"));
        filters.put("openAt", before.toOffsetDateTime().toString());
        assertThat(catalog.items(filters, null).items()).hasSize(3);
        filters.put("openAt", before.plusMinutes(1).toOffsetDateTime().toString());
        assertThat(catalog.items(filters, null).items()).isEmpty();
    }

    @Test
    void unknownPriceAndOldEvidenceDoNotMeetBudget() {
        jdbc.update(
                "UPDATE catalog_offer SET fresh_until=UTC_TIMESTAMP()-INTERVAL 1 HOUR WHERE release_id='demo'");
        assertThat(catalog.items(Map.of("maxPrice", "20.00"), null).items()).isEmpty();
        assertThat(catalog.items(Map.of(), null).items()).hasSize(4);
        assertThat(catalog.candidates(Map.of("mode", "DELIVERY"), false)).isEmpty();
    }

    @Test
    void v5PriceConditionDefaultsToUnknownAndExcludesMemberOrUnknownFromBudget() {
        // 1. Verify Flyway V5 default 'UNKNOWN' and V9 exact-case CHECK constraint on MySQL
        // `prices`.
        jdbc.update(
                "INSERT IGNORE INTO dish_type_taxonomy (dish_type, dish_type_zh, dish_type_en) VALUES ('STIR_FRY_MAIN', '热菜/炒菜/主菜', 'Stir Fry Main')");
        jdbc.update(
                """
                INSERT IGNORE INTO restaurants (restaurant_id, name_original, area_id, suburb, postcode)
                VALUES ('v5-rest', 'V5 Test Bistro', 'sydney_kingsford', 'Kingsford', '2032')
                """);
        jdbc.update(
                """
                INSERT IGNORE INTO dishes (dish_id, restaurant_id, area_id, name_original, normalized_name_key, dish_type, dish_type_zh, source_channels, extraction_method)
                VALUES ('v5-dish', 'v5-rest', 'sydney_kingsford', 'Steak', 'steak', 'STIR_FRY_MAIN', '热菜/炒菜/主菜', 'GOOGLE_MAPS', 'CV_VLM_OCR')
                """);
        try {
            jdbc.update(
                    "DELETE FROM prices WHERE price_id IN ('v5-default-price', 'v5-bad-price', 'v5-lower-price')");
            jdbc.update(
                    """
                    INSERT INTO prices (price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key, base_price, price_status, extraction_method)
                    VALUES ('v5-default-price', 'v5-rest', 'v5-dish', 'GOOGLE_MAPS', 'DINE_IN', 'MEMBER', 9.00, 'VALID', 'CV_VLM_OCR')
                    """);
            assertThat(
                            jdbc.queryForObject(
                                    "SELECT price_condition FROM prices WHERE price_id = 'v5-default-price'",
                                    String.class))
                    .isEqualTo("UNKNOWN");
            assertThatThrownBy(
                            () ->
                                    jdbc.update(
                                            """
                                            INSERT INTO prices (price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key, base_price, price_status, price_condition, extraction_method)
                                            VALUES ('v5-bad-price', 'v5-rest', 'v5-dish', 'GOOGLE_MAPS', 'DINE_IN', 'BAD', 9.00, 'VALID', 'INVALID_COND', 'CV_VLM_OCR')
                                            """))
                    .isInstanceOf(DataAccessException.class)
                    .hasMessageContaining("chk_prices_condition");
            // V9 utf8mb4_0900_bin rejects lowercase 'standard' just like SQLite CHECK.
            assertThatThrownBy(
                            () ->
                                    jdbc.update(
                                            """
                                            INSERT INTO prices (price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key, base_price, price_status, price_condition, extraction_method)
                                            VALUES ('v5-lower-price', 'v5-rest', 'v5-dish', 'GOOGLE_MAPS', 'DINE_IN', 'LOW', 9.00, 'VALID', 'standard', 'CV_VLM_OCR')
                                            """))
                    .isInstanceOf(DataAccessException.class)
                    .hasMessageContaining("chk_prices_condition");
        } finally {
            jdbc.update(
                    "DELETE FROM prices WHERE price_id IN ('v5-default-price', 'v5-bad-price', 'v5-lower-price')");
            jdbc.update("DELETE FROM dishes WHERE dish_id = 'v5-dish'");
            jdbc.update("DELETE FROM restaurants WHERE restaurant_id = 'v5-rest'");
        }

        // 2. Verify domain eligibility windows return null for MEMBER_ONLY and UNKNOWN.
        var memberOffer =
                new Offer(
                        "p-mem",
                        "demo-cafe",
                        "demo-curry",
                        "Yellow Curry",
                        null,
                        null,
                        null,
                        "CURRY",
                        "MEMBER",
                        "Member",
                        "GOOGLE_MAPS",
                        500,
                        "VALID",
                        "MEMBER_ONLY",
                        "OBSERVED",
                        Instant.now(),
                        Map.of(),
                        "MILD",
                        "SINGLE",
                        false,
                        null);
        var unknownOffer =
                new Offer(
                        "p-unk",
                        "demo-cafe",
                        "demo-curry",
                        "Yellow Curry",
                        null,
                        null,
                        null,
                        "CURRY",
                        "REGULAR",
                        "Regular",
                        "UBER_EATS",
                        500,
                        "VALID",
                        "UNKNOWN",
                        "OBSERVED",
                        Instant.now(),
                        Map.of(),
                        "MILD",
                        "SINGLE",
                        false,
                        null);
        assertThat(memberOffer.eligibleFrom()).isNull();
        assertThat(memberOffer.eligibleUntil()).isNull();
        assertThat(unknownOffer.eligibleFrom()).isNull();
        assertThat(unknownOffer.eligibleUntil()).isNull();

        // 3. Valid, fresh $5.00 offers marked MEMBER_ONLY or UNKNOWN must never enter budget
        // queries.
        int u1 =
                jdbc.update(
                        """
                        UPDATE catalog_offer
                        SET price_cents = 500, eligible_from = NULL, eligible_until = NULL,
                            payload = JSON_SET(payload, '$.priceCents', 500, '$.condition', 'MEMBER_ONLY')
                        WHERE release_id = 'demo' AND price_id = 'demo-dine'
                        """);
        int u2 =
                jdbc.update(
                        """
                        UPDATE catalog_offer
                        SET price_cents = 500, eligible_from = NULL, eligible_until = NULL,
                            payload = JSON_SET(payload, '$.priceCents', 500, '$.condition', 'UNKNOWN')
                        WHERE release_id = 'demo' AND price_id = 'demo-delivery'
                        """);
        assertThat(u1).isEqualTo(1);
        assertThat(u2).isEqualTo(1);
        assertThat(catalog.items(Map.of("maxPrice", "10.00"), null).items()).isEmpty();
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN", "maxPrice", "10.00"), false))
                .isEmpty();
        assertThat(catalog.candidates(Map.of("mode", "DELIVERY", "maxPrice", "10.00"), false))
                .isEmpty();
        // Without maxPrice, the 4 offers remain browsable, while only STANDARD offers ($15/$18)
        // enter budget.
        assertThat(catalog.items(Map.of("maxPrice", "20.00"), null).items())
                .extracting("priceId")
                .containsExactlyInAnyOrder("demo-pork", "demo-fish");

        // 4. Verify CatalogValidation fish anti-pattern masks align with enrichment/importer.
        Instant now = Instant.now();
        Offer avocadoNigiri =
                new Offer(
                        "p-avo",
                        "demo-cafe",
                        "demo-avo",
                        "Avocado Nigiri",
                        null,
                        null,
                        null,
                        "SUSHI_SASHIMI",
                        "REGULAR",
                        "Regular",
                        "GOOGLE_MAPS",
                        600,
                        "VALID",
                        "STANDARD",
                        "OBSERVED",
                        now,
                        Map.of("allergen_fish", "UNKNOWN"),
                        "NONE",
                        "SINGLE",
                        false,
                        null);
        CatalogValidation.offer(avocadoNigiri, now);

        Offer avocadoNigiriWithSalmon =
                new Offer(
                        "p-avo-salmon",
                        "demo-cafe",
                        "demo-avo-s",
                        "Avocado Nigiri with Salmon",
                        null,
                        null,
                        null,
                        "SUSHI_SASHIMI",
                        "REGULAR",
                        "Regular",
                        "GOOGLE_MAPS",
                        800,
                        "VALID",
                        "STANDARD",
                        "OBSERVED",
                        now,
                        Map.of("allergen_fish", "UNKNOWN"),
                        "NONE",
                        "SINGLE",
                        false,
                        null);
        assertThatThrownBy(() -> CatalogValidation.offer(avocadoNigiriWithSalmon, now))
                .isInstanceOf(BizException.class);
    }
}
