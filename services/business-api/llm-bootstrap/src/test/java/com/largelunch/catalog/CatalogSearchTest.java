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
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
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
}
