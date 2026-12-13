package com.largelunch.catalog;

import static com.largelunch.domain.catalog.ReleaseData.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.largelunch.IntegrationTest;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.app.catalog.ReleaseService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.CatalogData.Offer;
import com.largelunch.domain.catalog.CatalogData.Venue;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.context.jdbc.Sql;

@Sql("/catalog/demo.sql")
class CatalogReleaseTest extends IntegrationTest {
    @Autowired CatalogService catalog;
    @Autowired ReleaseService releases;

    @Test
    @WithMockUser(roles = "OPERATOR")
    void operatorCannotPublish() throws Exception {
        mvc.perform(post("/api/v1/admin/catalog-releases/demo/publish"))
                .andExpect(status().isForbidden());
    }

    @Test
    void attributeVerificationIsScopedToReleaseAndVariant() {
        var filters = Map.of("mode", "DINE_IN", "allergens", "peanut", "allergenMode", "STRICT");
        assertThat(catalog.items(filters, null).items()).isEmpty();
        releases.verify(
                "123",
                new Verification(
                        "demo",
                        "demo-curry",
                        "CHICKEN",
                        "cert_vegetarian",
                        "CONFIRMED_ABSENT",
                        "manual-1"));
        assertThat(catalog.items(filters, null).items()).isEmpty();
        releases.verify(
                "123",
                new Verification(
                        "demo",
                        "demo-curry",
                        "CHICKEN",
                        "allergen_peanut",
                        "CONFIRMED_ABSENT",
                        "manual-2"));
        var result = catalog.items(filters, null);
        assertThat(result.items()).hasSize(1);
        assertThat(result.items().getFirst().variantKey()).isEqualTo("CHICKEN");
        assertThat(result.items().getFirst().facets())
                .containsEntry("allergen_peanut", "CONFIRMED_ABSENT");
        assertThat(
                        catalog.items(
                                        Map.of("allergens", "peanut,egg", "allergenMode", "STRICT"),
                                        null)
                                .items())
                .isEmpty();
    }

    @Test
    void strictAllergenModeRejectsAutoConfirmedAbsentWhenOnlyProteinIsVerified() {
        // Simulate an AUTO MENU_LABEL allergen_peanut=CONFIRMED_ABSENT in offer payload while ONLY
        // protein_chicken is human-verified in facet_verification.
        jdbc.update(
                """
                UPDATE catalog_offer
                SET payload = JSON_SET(payload, '$.facets.allergen_peanut', 'CONFIRMED_ABSENT')
                WHERE release_id = 'demo' AND price_id = 'demo-dine'
                """);
        releases.verify(
                "reviewer-1",
                new Verification(
                        "demo", "demo-curry", "CHICKEN", "protein_chicken", "PRESENT", "manual-p"));

        var strictPeanut =
                Map.of("mode", "DINE_IN", "allergens", "peanut", "allergenMode", "STRICT");
        var blocked = catalog.items(strictPeanut, null);
        assertThat(blocked.items()).isEmpty();
        assertThat(blocked.emptyReason()).isEqualTo("STRICT_NO_VERIFIED_DATA");

        // Verifying allergen_peanut with CONFIRMED_PRESENT must still block STRICT mode.
        releases.verify(
                "reviewer-1",
                new Verification(
                        "demo",
                        "demo-curry",
                        "CHICKEN",
                        "allergen_peanut",
                        "CONFIRMED_PRESENT",
                        "manual-peanut-pos"));
        assertThat(catalog.items(strictPeanut, null).items()).isEmpty();

        // Only verifying allergen_peanut = CONFIRMED_ABSENT allows STRICT to pass.
        releases.verify(
                "reviewer-1",
                new Verification(
                        "demo",
                        "demo-curry",
                        "CHICKEN",
                        "allergen_peanut",
                        "CONFIRMED_ABSENT",
                        "manual-peanut-ok"));
        var allowed = catalog.items(strictPeanut, null);
        assertThat(allowed.items()).hasSize(1);
        assertThat(allowed.items().getFirst().dishId()).isEqualTo("demo-curry");
        assertThat(allowed.items().getFirst().variantKey()).isEqualTo("CHICKEN");
    }

    @Test
    void stagedPublicationRevocationAndRollback() throws Exception {
        String id = "release-test";
        var metadata = new NewRelease(id, "a".repeat(64), "test", 1, 1);
        assertThatThrownBy(() -> releases.create("operator", metadata))
                .isInstanceOf(BizException.class);
        Policy allowed =
                new Policy(
                        1,
                        "ALLOWED",
                        "ALLOWED",
                        "UNKNOWN",
                        Instant.now().plusSeconds(300),
                        "permission-1");
        releases.updatePolicy("operator", "GOOGLE_MAPS", allowed);
        releases.updatePolicy("operator", "UBER_EATS", allowed);
        releases.create("operator", metadata);
        var venue =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT profile FROM catalog_venue WHERE release_id='demo'",
                                String.class),
                        Venue.class);
        var offer =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT payload FROM catalog_offer WHERE release_id='demo' AND price_id='demo-dine'",
                                String.class),
                        Offer.class);
        var bytes = json.writeValueAsBytes(new Chunk(0, List.of(venue), List.of(offer)));
        String hash = releases.append(id, bytes);
        assertThat(releases.append(id, bytes)).isEqualTo(hash);
        assertThatThrownBy(() -> releases.complete("operator", id, new Check("a".repeat(64))))
                .isInstanceOf(BizException.class);
        String manifest =
                HexFormat.of()
                        .formatHex(
                                MessageDigest.getInstance("SHA-256")
                                        .digest(hash.getBytes(StandardCharsets.US_ASCII)));
        releases.complete("operator", id, new Check(manifest));
        assertThatThrownBy(() -> releases.activate("publisher", id, false))
                .isInstanceOf(BizException.class);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(4);
        releases.review("reviewer", id, new Review(manifest, true, "synthetic"));
        releases.activate("publisher", id, false);
        releases.activate("publisher", id, false);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(1);
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN"), false)).hasSize(1);
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN"), true)).isEmpty();
        releases.updatePolicy(
                "operator",
                "GOOGLE_MAPS",
                new Policy(
                        2,
                        "ALLOWED",
                        "DENIED",
                        "DENIED",
                        Instant.now().plusSeconds(300),
                        "permission-ended"));
        assertThat(catalog.items(Map.of(), null).items()).isEmpty();
        releases.activate("publisher", "demo", true);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(4);
        releases.withdraw("publisher", id);
        assertThatThrownBy(() -> releases.activate("publisher", id, true))
                .isInstanceOf(BizException.class);
    }
}
