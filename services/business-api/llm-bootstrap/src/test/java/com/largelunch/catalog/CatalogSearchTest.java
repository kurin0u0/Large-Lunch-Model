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
    void distinguishMissingResourcesFromFilteredResults() throws Exception {
        mvc.perform(get("/api/v1/restaurants/missing/menu")).andExpect(status().isNotFound());
        mvc.perform(get("/api/v1/restaurants/demo-cafe/menu").param("maxPrice", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.emptyReason").value("NO_MATCH"));
        mvc.perform(get("/api/v1/menu-items/missing")).andExpect(status().isNotFound());
        mvc.perform(
                        get("/api/v1/menu-items/demo-curry")
                                .param("allergens", "peanut")
                                .param("allergenMode", "STRICT"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.emptyReason").value("STRICT_NO_VERIFIED_DATA"));
        // Another dish meets the budget but sashimi does not. Diagnostics must keep the path scope.
        mvc.perform(
                        get("/api/v1/menu-items/demo-sashimi")
                                .param("maxPrice", "12")
                                .param("allergens", "peanut")
                                .param("allergenMode", "STRICT"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.emptyReason").value("NO_MATCH"));
    }

    @Test
    void fishGuardChecksTranslationsAndVariantLabelsIndependently() throws Exception {
        var item =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT payload FROM catalog_offer WHERE release_id='demo' AND price_id='demo-dine'",
                                String.class),
                        com.fasterxml.jackson.databind.node.ObjectNode.class);
        for (var field :
                Map.of("nameZh", "三文鱼刺身", "nameEn", "Salmon special", "variantLabel", "Tuna")
                        .entrySet()) {
            var suspicious =
                    json.treeToValue(
                            item.deepCopy().put(field.getKey(), field.getValue()), Offer.class);
            assertThatThrownBy(() -> CatalogValidation.offer(suspicious, Instant.now()))
                    .isInstanceOf(BizException.class);
        }
        CatalogValidation.offer(
                json.treeToValue(
                        item.put("nameZh", "鱼香茄子").put("nameEn", "Fish-fragrant eggplant"),
                        Offer.class),
                Instant.now());
    }

    @Test
    void strictDiagnosticRetainsBudgetAndRestaurantFilters() {
        var filters = Map.of("allergens", "fish", "allergenMode", "STRICT", "maxPrice", "1");
        assertThat(catalog.items(filters, null).emptyReason()).isEqualTo("NO_MATCH");
        assertThat(catalog.restaurants(filters).emptyReason()).isEqualTo("NO_MATCH");
        assertThat(
                        catalog.restaurants(
                                        Map.of(
                                                "allergens",
                                                "fish",
                                                "allergenMode",
                                                "STRICT",
                                                "maxPrice",
                                                "12"))
                                .emptyReason())
                .isEqualTo("STRICT_NO_VERIFIED_DATA");
    }

    @Test
    void recommendationsPreserveWarningsAndRequireEvidenceOnlyInStrictMode() {
        var filters = Map.of("mode", "DINE_IN", "excludeProteins", "pork", "allergens", "fish");
        var choices = catalog.candidates(filters, false);
        assertThat(choices).extracting(Candidate::priceId).containsExactly("demo-dine");
        assertThat(json.valueToTree(choices).at("/0/warnings").toString())
                .contains("ALLERGEN_UNKNOWN:fish", "PROTEIN_UNKNOWN:pork");
        var strict = new java.util.HashMap<>(filters);
        strict.put("allergenMode", "STRICT");
        assertThat(catalog.candidates(strict, false)).isEmpty();
        verify("demo-curry", "CHICKEN", "allergen_fish", "CONFIRMED_ABSENT");
        assertThat(catalog.candidates(strict, false)).isEmpty();
        verify("demo-curry", "CHICKEN", "protein_pork", "CONFIRMED_ABSENT");
        assertThat(catalog.candidates(strict, false))
                .extracting(Candidate::priceId)
                .containsExactly("demo-dine");
        assertThat(catalog.items(strict, null).items())
                .extracting(CatalogService.ItemVO::priceId)
                .containsExactly("demo-dine");
    }

    private void verify(String dish, String variant, String key, String value) {
        jdbc.update(
                """
            INSERT INTO facet_verification(release_id,dish_id,variant_key,attr_key,verified_value,verified_by,evidence_ref)
            VALUES ('demo',?,?,?,?,'reviewer','receipt')
            """,
                dish,
                variant,
                key,
                value);
    }

    @Test
    void inconclusiveReviewCannotErasePositiveIngredientEvidence() {
        verify("demo-curry", "PORK", "protein_pork", "UNKNOWN");
        verify("demo-sashimi", "REGULAR", "allergen_fish", "UNKNOWN");
        var filters = Map.of("mode", "DINE_IN", "excludeProteins", "pork", "allergens", "fish");
        assertThat(catalog.items(filters, null).items())
                .extracting(CatalogService.ItemVO::priceId)
                .containsExactly("demo-dine");
        assertThat(catalog.candidates(filters, false))
                .extracting(Candidate::priceId)
                .containsExactly("demo-dine");
        assertThat(
                        catalog.restaurants(
                                        Map.of(
                                                "mode",
                                                "DINE_IN",
                                                "dishType",
                                                "SUSHI_SASHIMI",
                                                "allergens",
                                                "fish"))
                                .items())
                .isEmpty();
        var fish = catalog.items(Map.of(), "demo-sashimi").items().getFirst();
        assertThat(fish.facets()).containsEntry("allergen_fish", "LIKELY_PRESENT");
        assertThat(fish.verifiedAttributes()).doesNotContain("allergen_fish");
    }

    @Test
    void inconclusiveReviewDoesNotCertifyAnAutomaticAbsence() {
        jdbc.update(
                """
            UPDATE catalog_offer SET payload=JSON_SET(payload,
                '$.facets.allergen_peanut','CONFIRMED_ABSENT',
                '$.facets.cert_vegetarian','CONFIRMED_PRESENT')
            WHERE release_id='demo' AND price_id='demo-dine'
            """);
        verify("demo-curry", "CHICKEN", "allergen_peanut", "UNKNOWN");
        verify("demo-curry", "CHICKEN", "cert_vegetarian", "UNKNOWN");
        var filters = Map.of("mode", "DINE_IN", "allergens", "peanut", "maxPrice", "12.00");
        var item = catalog.items(filters, null).items().getFirst();
        assertThat(item.facets())
                .containsEntry("allergen_peanut", "UNKNOWN")
                .containsEntry("cert_vegetarian", "UNKNOWN");
        assertThat(item.verifiedAttributes()).isEmpty();
        assertThat(catalog.candidates(filters, false).getFirst().warnings())
                .contains("ALLERGEN_UNKNOWN:peanut");
        assertThat(
                        catalog.candidates(
                                Map.of(
                                        "mode",
                                        "DINE_IN",
                                        "allergens",
                                        "peanut",
                                        "allergenMode",
                                        "STRICT"),
                                false))
                .isEmpty();
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN", "diet", "vegetarian"), false))
                .isEmpty();
    }

    @Test
    void revalidationChecksSelectedOfferEvenWhenRankingChanges() {
        var filters = Map.of("mode", "DINE_IN", "excludeProteins", "pork");
        var original = catalog.candidates(filters, false);
        assertThat(original).isNotEmpty();
        var selected = original.getFirst();
        jdbc.update(
                """
            INSERT INTO catalog_offer(release_id,restaurant_id,price_id,dish_id,variant_key,channel,dish_type,price_status,
                                      price_cents,eligible_from,eligible_until,observed_at,fresh_until,payload)
            SELECT release_id,restaurant_id,concat('new',n),concat('new-dish',n),variant_key,channel,dish_type,price_status,
                   price_cents,eligible_from,eligible_until,observed_at,fresh_until,
                   JSON_SET(payload,'$.priceId',concat('new',n),'$.dishId',concat('new-dish',n),'$.wilsonScore',0.99)
            FROM catalog_offer JOIN JSON_TABLE(?, '$[*]' COLUMNS (n INT PATH '$')) numbers
            WHERE release_id='demo' AND price_id='demo-dine'
            """,
                java.util.stream.IntStream.range(0, 30).boxed().toList().toString());
        assertThat(catalog.candidates(filters, false)).doesNotContain(selected);
        assertThat(catalog.revalidate(selected, filters, false)).isTrue();
        verify("demo-curry", "CHICKEN", "protein_pork", "PRESENT");
        assertThat(catalog.revalidate(selected, filters, false)).isFalse();
    }

    @Test
    void hoursUseIndependentFreshnessWindow() throws Exception {
        var inThirtyDays = Instant.now().plusSeconds(30L * 86400).toString();
        mvc.perform(get("/api/v1/restaurants/demo-cafe").param("openAt", inThirtyDays))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.hoursObservedAt").isNotEmpty())
                .andExpect(
                        jsonPath("$.data.openingStatus")
                                .value(org.hamcrest.Matchers.oneOf("OPEN", "CLOSED")));
        var expired = Map.of("openAt", Instant.now().plusSeconds(91L * 86400).toString());
        assertThat(catalog.restaurant("demo-cafe", expired).openingStatus())
                .isEqualTo("HOURS_UNKNOWN");
    }

    @Test
    void onlyPublicResponsesRevalidateUsingBusinessContent() throws Exception {
        var initial =
                mvc.perform(get("/api/v1/menu-items"))
                        .andExpect(status().isOk())
                        .andReturn()
                        .getResponse();
        assertThat(initial.getHeader("Cache-Control")).contains("public", "must-revalidate");
        String tag = initial.getHeader("ETag");
        assertThat(tag).isNotBlank();
        mvc.perform(get("/api/v1/menu-items").header("If-None-Match", tag))
                .andExpect(status().isNotModified())
                .andExpect(
                        org.springframework.test.web.servlet.result.MockMvcResultMatchers.content()
                                .string(""));
        verify("demo-curry", "CHICKEN", "protein_pork", "PRESENT");
        var changed =
                mvc.perform(get("/api/v1/menu-items").header("If-None-Match", tag))
                        .andExpect(status().isOk())
                        .andReturn()
                        .getResponse();
        assertThat(changed.getHeader("ETag")).isNotEqualTo(tag);
        assertThat(
                        mvc.perform(get("/api/v1/taxonomy"))
                                .andReturn()
                                .getResponse()
                                .getHeader("Cache-Control"))
                .contains("public", "max-age=60");
        for (String path :
                java.util.List.of(
                        "/api/v1/menu-items?near=-33,151",
                        "/api/v1/menu-items?q=secret",
                        "/api/v1/menu-items?limit=-1",
                        "/api/v1/restaurants/missing")) {
            var res = mvc.perform(get(path)).andReturn().getResponse();
            assertThat(res.getHeader("Cache-Control")).contains("no-store");
            assertThat(res.getHeader("ETag")).isNull();
        }
        var privateResponse =
                mvc.perform(get("/api/v1/menu-items").header("Cookie", "refresh=opaque"))
                        .andReturn()
                        .getResponse();
        assertThat(privateResponse.getHeader("Cache-Control")).contains("no-store");
        assertThat(privateResponse.getHeader("ETag")).isNull();
    }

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
