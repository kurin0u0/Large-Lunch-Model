package com.largelunch.catalog;

import static com.largelunch.domain.catalog.ReleaseData.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.node.ObjectNode;
import com.largelunch.IntegrationTest;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.app.catalog.ReleaseService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.CatalogData.Offer;
import com.largelunch.domain.catalog.CatalogData.Venue;
import com.largelunch.domain.catalog.ReleaseCarryForward;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.Collections;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.MediaType;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

@Sql("/catalog/demo.sql")
class CatalogReleaseTest extends IntegrationTest {
    @Autowired CatalogService catalog;
    @Autowired ReleaseService releases;

    @Test
    @org.springframework.transaction.annotation.Transactional
    void bulkCarryPreservesEveryAttributeWhenOneVariantStraddlesTwoPages() throws Exception {
        jdbc.update(
                "UPDATE source_policy SET storage_allowed='ALLOWED', display_allowed='ALLOWED',expires_at=UTC_TIMESTAMP()+INTERVAL 1 DAY");
        var venue =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT profile FROM catalog_venue WHERE release_id='demo'",
                                String.class),
                        Venue.class);
        var template =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT payload FROM catalog_offer WHERE release_id='demo' AND price_id='demo-dine'",
                                String.class),
                        ObjectNode.class);
        var offers = new java.util.ArrayList<Offer>();
        for (int n = 0; n < 43; n++) {
            offers.add(
                    json.treeToValue(
                            template.put("priceId", "p" + n).put("dishId", "d" + n), Offer.class));
        }
        publishSingleChunk("bulk-a", "e".repeat(64), "rules1", venue, offers);
        jdbc.update(
                """
            INSERT INTO facet_verification(release_id,dish_id,variant_key,attr_key,verified_value,verified_by,evidence_ref)
            SELECT o.release_id,o.dish_id,o.variant_key,CONCAT('allergen_',k.name),'CONFIRMED_ABSENT','reviewer','proof'
            FROM catalog_offer o CROSS JOIN JSON_TABLE(?, '$[*]' COLUMNS(name VARCHAR(32) PATH '$')) k
            WHERE o.release_id='bulk-a'
            """,
                json.writeValueAsString(com.largelunch.domain.catalog.CatalogData.ALLERGENS));
        publishSingleChunk("bulk-b", "f".repeat(64), "rules2", venue, offers);
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM facet_verification WHERE release_id='bulk-b' AND source_release_id='bulk-a'",
                                Integer.class))
                .isEqualTo(516);
        assertThat(releases.queue()).isEmpty();
    }

    @Test
    void strictProteinAndRecommendationDietRequireHumanVerification() {
        jdbc.update(
                """
                UPDATE catalog_offer SET payload=JSON_SET(payload,'$.facets.cert_gluten_free','CONFIRMED_PRESENT',
                    '$.facets.protein_pork','CONFIRMED_ABSENT') WHERE release_id='demo' AND price_id='demo-dine'
                """);
        var strict = Map.of("mode", "DINE_IN", "excludeProteins", "pork", "allergenMode", "STRICT");
        var diet = Map.of("mode", "DINE_IN", "diet", "gluten_free");
        assertThat(catalog.items(strict, null).emptyReason()).isEqualTo("STRICT_NO_VERIFIED_DATA");
        assertThat(catalog.candidates(strict, false)).isEmpty();
        assertThat(catalog.items(diet, null).items()).hasSize(1);
        assertThat(catalog.candidates(diet, false)).isEmpty();
        releases.verifyBatch(
                "reviewer",
                List.of(
                        new Verification(
                                "demo",
                                "demo-curry",
                                "CHICKEN",
                                "protein_pork",
                                "CONFIRMED_ABSENT",
                                "review"),
                        new Verification(
                                "demo",
                                "demo-curry",
                                "CHICKEN",
                                "cert_gluten_free",
                                "CONFIRMED_PRESENT",
                                "review")));
        assertThat(catalog.items(strict, null).items())
                .extracting("priceId")
                .containsExactly("demo-dine");
        assertThat(catalog.candidates(diet, false))
                .extracting("priceId")
                .containsExactly("demo-dine");
    }

    @Test
    void reviewQueueRemainsReadableWhileAnotherSessionLocksThePointer() throws Exception {
        try (var connection = jdbc.getDataSource().getConnection();
                var executor = Executors.newSingleThreadExecutor()) {
            connection.setAutoCommit(false);
            try (var statement = connection.createStatement()) {
                statement
                        .executeQuery(
                                "SELECT active_release_id FROM catalog_state WHERE state_id=1 FOR UPDATE")
                        .close();
                try {
                    assertThat(executor.submit(() -> releases.queue()).get(3, TimeUnit.SECONDS))
                            .isEmpty();
                } finally {
                    connection.rollback();
                }
            }
        }
    }

    @Test
    @WithMockUser(roles = "REVIEWER")
    void pageConflictsAndDismissOnlyAfterCurrentReleaseReview() throws Exception {
        jdbc.update(
                "UPDATE catalog_offer SET payload=JSON_SET(payload,'$.conflict',CAST('true' AS JSON)) WHERE release_id='demo'");
        String url = "/api/v1/admin/facet-review-queue";
        mvc.perform(get(url).param("offset", "1").param("limit", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.length()").value(1))
                .andExpect(jsonPath("$.data[0].variant_key").value("PORK"));
        mvc.perform(get(url).param("limit", "101")).andExpect(status().isBadRequest());
        mvc.perform(get(url).param("offset", "-1")).andExpect(status().isBadRequest());
        releases.verify(
                "reviewer",
                new Verification(
                        "demo", "demo-curry", "CHICKEN", "protein_pork", "UNKNOWN", "uncertain"));
        assertThat(releases.queue()).hasSize(3);
        releases.verify(
                "reviewer",
                new Verification(
                        "demo",
                        "demo-curry",
                        "CHICKEN",
                        "protein_pork",
                        "CONFIRMED_ABSENT",
                        "confirmed"));
        assertThat(releases.queue())
                .hasSize(2)
                .noneMatch(row -> "CHICKEN".equals(row.get("variant_key")));
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN"), false)).isEmpty();
    }

    @ParameterizedTest
    @ValueSource(strings = {"USER", "OPERATOR", "REVIEWER", "PUBLISHER"})
    void catalogAdminPermissionsCoverEveryRouteAndAlias(String role) throws Exception {
        String root = "/api/v1/admin";
        String policies = root + "/source-policies/GOOGLE_MAPS";
        String batches = root + "/ingestion/batches";
        String release = root + "/catalog-releases/demo";
        for (String url :
                List.of(policies, root + "/catalog-releases", release, batches + "/demo")) {
            mvc.perform(get(url).with(user(role).roles(role)))
                    .andExpect("USER".equals(role) ? status().isForbidden() : status().isOk());
        }
        if (!"OPERATOR".equals(role)) {
            deny(
                    role,
                    patch(policies),
                    patch(root + "/sources/GOOGLE_MAPS"),
                    post(batches),
                    post(batches + "/demo/records"),
                    post(batches + "/demo/complete"));
        }
        if (!"REVIEWER".equals(role)) {
            deny(
                    role,
                    get(root + "/facet-review-queue"),
                    post(release + "/review"),
                    post(batches + "/demo/review"),
                    post(root + "/facet-verifications"));
            mvc.perform(
                            post(BATCH)
                                    .with(user(role).roles(role))
                                    .contentType(MediaType.APPLICATION_JSON)
                                    .content(json.writeValueAsBytes(List.of(peanut("CHICKEN")))))
                    .andExpect(status().isForbidden());
        }
        if (!"PUBLISHER".equals(role)) {
            deny(
                    role,
                    post(release + "/publish"),
                    post(batches + "/demo/publish"),
                    post(release + "/rollback"),
                    post(release + "/withdraw"),
                    post(root + "/menu-snapshots/demo/withdraw"));
        }
    }

    private void deny(String role, MockHttpServletRequestBuilder... requests) throws Exception {
        for (var request : requests) {
            mvc.perform(
                            request.with(user(role).roles(role))
                                    .contentType(MediaType.APPLICATION_JSON)
                                    .content("{}"))
                    .andExpect(status().isForbidden());
        }
    }

    @Test
    @org.springframework.transaction.annotation.Transactional
    void threeHopsPreserveOriginalEvidenceAndQueueNewRisksFromEitherChannel() throws Exception {
        jdbc.update(
                "UPDATE source_policy SET storage_allowed='ALLOWED', display_allowed='ALLOWED',expires_at=UTC_TIMESTAMP()+INTERVAL 1 DAY");
        var venue =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT profile FROM catalog_venue WHERE release_id='demo'",
                                String.class),
                        Venue.class);
        var base =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT payload FROM catalog_offer WHERE release_id='demo' AND price_id='demo-dine'",
                                String.class),
                        ObjectNode.class);
        base.putObject("facets");
        var dine = json.treeToValue(base, Offer.class);
        var deliveryJson = base.deepCopy().put("channel", "UBER_EATS").put("priceId", "second");
        var delivery = json.treeToValue(deliveryJson, Offer.class);
        publishSingleChunk("hops1", "a".repeat(64), "rules1", venue, List.of(dine, delivery));
        for (String cert :
                List.of("cert_halal", "cert_gluten_free", "cert_vegan", "cert_vegetarian")) {
            releases.verify(
                    "reviewer",
                    new Verification(
                            "hops1",
                            dine.dishId(),
                            dine.variantKey(),
                            cert,
                            cert.equals("cert_vegan") ? "OPTION_AVAILABLE" : "CONFIRMED_PRESENT",
                            "proof"));
        }
        releases.verify(
                "reviewer",
                new Verification(
                        "hops1",
                        dine.dishId(),
                        dine.variantKey(),
                        "allergen_peanut",
                        "CONFIRMED_ABSENT",
                        "proof"));
        publishSingleChunk("hops2", "b".repeat(64), "rules2", venue, List.of(delivery, dine));
        deliveryJson
                .putObject("facets")
                .put("protein_pork", "PRESENT")
                .put("allergen_wheat", "LIKELY_PRESENT")
                .put("cert_vegan", "CONFIRMED_ABSENT");
        publishSingleChunk(
                "hops3",
                "c".repeat(64),
                "rules3",
                venue,
                List.of(dine, json.treeToValue(deliveryJson, Offer.class)));
        assertThat(releases.queue())
                .extracting(r -> r.get("attr_key"))
                .containsExactlyInAnyOrder(
                        "cert_halal", "cert_gluten_free", "cert_vegetarian", "cert_vegan");
        assertThat(releases.queue())
                .allSatisfy(r -> assertThat(r).containsEntry("reason", "NEW_RISK_SIGNAL"));
        assertThat(
                        jdbc.queryForObject(
                                "SELECT source_release_id FROM facet_verification WHERE release_id='hops3' AND attr_key='allergen_peanut'",
                                String.class))
                .isEqualTo("hops1");
        releases.withdraw("publisher", "hops3");
        assertThat(releases.queue()).isEmpty();
        publishSingleChunk("hops4", "d".repeat(64), "rules4", venue, List.of(dine, delivery));
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM facet_verification WHERE release_id='hops4'",
                                Integer.class))
                .isZero();
    }

    @Test
    @WithMockUser(roles = "OPERATOR")
    void operatorCannotPublish() throws Exception {
        mvc.perform(post("/api/v1/admin/catalog-releases/demo/publish"))
                .andExpect(status().isForbidden());
    }

    private static final String BATCH = "/api/v1/admin/facet-verifications/batch";

    private long verificationRevision() {
        return jdbc.queryForObject(
                "SELECT verification_revision FROM catalog_state WHERE state_id=1", Long.class);
    }

    private static Verification peanut(String variant) {
        return new Verification(
                "demo", "demo-curry", variant, "allergen_peanut", "CONFIRMED_ABSENT", "manual");
    }

    @Test
    @WithMockUser(roles = "REVIEWER")
    void verificationBatchSharesOneRevisionAndLeavesExistingCursorUsable() throws Exception {
        var page = catalog.items(Map.of("limit", "1", "sort", "price"), null);
        long before = verificationRevision();
        mvc.perform(
                        post(BATCH)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(
                                        json.writeValueAsBytes(
                                                List.of(peanut("PORK"), peanut("CHICKEN")))))
                .andExpect(status().isOk());
        assertThat(verificationRevision()).isEqualTo(before + 1);
        assertThat(
                        jdbc.queryForList(
                                "SELECT verification_revision FROM facet_verification WHERE release_id='demo'",
                                Long.class))
                .containsExactly(before + 1, before + 1);
        assertThat(catalog.items(Map.of("cursor", page.cursor(), "sort", "price"), null).items())
                .hasSize(3);

        releases.verify("reviewer", peanut("PORK"));
        assertThat(verificationRevision()).isEqualTo(before + 2);
        assertThat(
                        jdbc.queryForList(
                                "SELECT verification_revision FROM facet_verification WHERE release_id='demo' ORDER BY variant_key",
                                Long.class))
                .containsExactly(before + 1, before + 2);
        assertThat(catalog.items(Map.of("cursor", page.cursor(), "sort", "price"), null).items())
                .hasSize(3);
    }

    @Test
    void concurrentReviewersSerializeAndKeepDistinctRevisions() throws Exception {
        long before = verificationRevision();
        var ready = new CyclicBarrier(2);
        try (var pool = Executors.newFixedThreadPool(2)) {
            var results =
                    List.of("CHICKEN", "PORK").stream()
                            .map(
                                    variant ->
                                            pool.submit(
                                                    () -> {
                                                        ready.await(10, TimeUnit.SECONDS);
                                                        releases.verify(
                                                                "reviewer-" + variant,
                                                                peanut(variant));
                                                        return null;
                                                    }))
                            .toList();
            for (var result : results) result.get(20, TimeUnit.SECONDS);
        }
        assertThat(verificationRevision()).isEqualTo(before + 2);
        assertThat(
                        jdbc.queryForList(
                                "SELECT verification_revision FROM facet_verification WHERE release_id='demo'",
                                Long.class))
                .containsExactlyInAnyOrder(before + 1, before + 2);
    }

    @Test
    @WithMockUser(roles = "ADMIN")
    void badOrDuplicateBatchRollsBackAllFacetsAuditAndRevision() throws Exception {
        var first = peanut("PORK");
        long before = verificationRevision();
        int events =
                jdbc.queryForObject(
                        "SELECT COUNT(*) FROM catalog_audit WHERE action_type='VERIFY'",
                        Integer.class);
        mvc.perform(
                        post(BATCH)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json.writeValueAsBytes(List.of(first, peanut("missing")))))
                .andExpect(status().isNotFound());
        for (var bad :
                List.of(
                        List.of(),
                        IntStream.range(0, 101).mapToObj(i -> peanut("variant-" + i)).toList(),
                        List.of(first, first),
                        Collections.singletonList(null))) {
            mvc.perform(
                            post(BATCH)
                                    .contentType(MediaType.APPLICATION_JSON)
                                    .content(json.writeValueAsBytes(bad)))
                    .andExpect(status().isBadRequest());
        }
        mvc.perform(
                        post(BATCH)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(
                                        json.writeValueAsBytes(
                                                List.of(
                                                        first,
                                                        new Verification(
                                                                "stale",
                                                                "demo-curry",
                                                                "CHICKEN",
                                                                "allergen_peanut",
                                                                "UNKNOWN",
                                                                "evidence")))))
                .andExpect(status().isConflict());
        assertThat(verificationRevision()).isEqualTo(before);
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM facet_verification WHERE release_id='demo'",
                                Integer.class))
                .isZero();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM catalog_audit WHERE action_type='VERIFY'",
                                Integer.class))
                .isEqualTo(events);
    }

    @Test
    @WithMockUser(roles = "OPERATOR")
    void operatorCannotVerifyBatch() throws Exception {
        mvc.perform(
                        post(BATCH)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json.writeValueAsBytes(List.of(peanut("PORK")))))
                .andExpect(status().isForbidden());
    }

    @Test
    void verificationCannotFollowAnIdenticallyNamedDishToAnotherRestaurant() throws Exception {
        var payload =
                json.readValue(
                        jdbc.queryForObject(
                                "SELECT payload FROM catalog_offer WHERE release_id='demo' AND price_id='demo-dine'",
                                String.class),
                        ObjectNode.class);
        Offer previous = json.treeToValue(payload, Offer.class);
        var changed = json.treeToValue(payload.put("restaurantId", "other-cafe"), Offer.class);
        var decision =
                ReleaseCarryForward.evaluate(
                        "allergen_peanut",
                        "CONFIRMED_ABSENT",
                        ReleaseCarryForward.contentFingerprint(List.of(previous)),
                        List.of(previous),
                        List.of(changed));
        assertThat(decision.carryForward()).isFalse();
        assertThat(decision.invalidationReason()).isEqualTo("CONTENT_CHANGED");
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
        int updated =
                jdbc.update(
                        """
                UPDATE catalog_offer
                SET payload = JSON_SET(payload, '$.facets.allergen_peanut', 'CONFIRMED_ABSENT')
                WHERE release_id = 'demo' AND price_id = 'demo-dine'
                """);
        assertThat(updated).isEqualTo(1);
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
    void variantVerificationIsCaseAndAccentExactAcrossItemsAndCandidates() throws Exception {
        String id = "release-exact-variant";
        long gmRev = ((Number) releases.policyFor("GOOGLE_MAPS").get("revision")).longValue();
        long ueRev = ((Number) releases.policyFor("UBER_EATS").get("revision")).longValue();
        try {
            releases.updatePolicy(
                    "operator",
                    "GOOGLE_MAPS",
                    new Policy(
                            gmRev,
                            "ALLOWED",
                            "ALLOWED",
                            "UNKNOWN",
                            Instant.now().plusSeconds(600),
                            "perm-exact-variant"));
            releases.updatePolicy(
                    "operator",
                    "UBER_EATS",
                    new Policy(
                            ueRev,
                            "ALLOWED",
                            "ALLOWED",
                            "UNKNOWN",
                            Instant.now().plusSeconds(600),
                            "perm-exact-variant"));
            releases.create(
                    "operator", new NewRelease(id, "b".repeat(64), "allergens:1.5.0", 1, 4));

            var venue =
                    json.readValue(
                            jdbc.queryForObject(
                                    "SELECT profile FROM catalog_venue WHERE release_id='demo'",
                                    String.class),
                            Venue.class);
            Instant now = Instant.now().minusSeconds(60);
            Offer upperChicken =
                    new Offer(
                            "p-upper",
                            venue.restaurantId(),
                            "dish-case",
                            "Peanut Test Curry",
                            null,
                            null,
                            null,
                            "CURRY",
                            "CHICKEN",
                            "Chicken",
                            "GOOGLE_MAPS",
                            1200,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of(
                                    "protein_chicken",
                                    "PRESENT",
                                    "allergen_peanut",
                                    "CONFIRMED_ABSENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer lowerChicken =
                    new Offer(
                            "p-lower",
                            venue.restaurantId(),
                            "dish-case",
                            "Peanut Test Curry",
                            null,
                            null,
                            null,
                            "CURRY",
                            "chicken",
                            "Satay Chicken",
                            "GOOGLE_MAPS",
                            1200,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of(
                                    "protein_chicken",
                                    "PRESENT",
                                    "allergen_peanut",
                                    "CONFIRMED_PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer plainCafe =
                    new Offer(
                            "p-cafe",
                            venue.restaurantId(),
                            "dish-accent",
                            "House Special",
                            null,
                            null,
                            null,
                            "CURRY",
                            "CAFE",
                            "Cafe",
                            "GOOGLE_MAPS",
                            1300,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer accentedCafe =
                    new Offer(
                            "p-cafe-acc",
                            venue.restaurantId(),
                            "dish-accent",
                            "House Special",
                            null,
                            null,
                            null,
                            "CURRY",
                            "CAFÉ",
                            "Café",
                            "GOOGLE_MAPS",
                            1300,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "CONFIRMED_PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);

            byte[] chunkBytes =
                    json.writeValueAsBytes(
                            new Chunk(
                                    0,
                                    List.of(venue),
                                    List.of(upperChicken, lowerChicken, plainCafe, accentedCafe)));
            String hash = releases.append("operator", id, chunkBytes);
            String manifest =
                    HexFormat.of()
                            .formatHex(
                                    MessageDigest.getInstance("SHA-256")
                                            .digest(hash.getBytes(StandardCharsets.US_ASCII)));
            releases.complete("operator", id, new Check(manifest));
            releases.review("reviewer", id, new Review(manifest, true, "exact-key-test"));
            releases.activate("publisher", id, false);

            // Verify ONLY uppercase CHICKEN and plain CAFE for allergen_peanut=CONFIRMED_ABSENT.
            releases.verify(
                    "reviewer-1",
                    new Verification(
                            id,
                            "dish-case",
                            "CHICKEN",
                            "allergen_peanut",
                            "CONFIRMED_ABSENT",
                            "ev-upper"));
            releases.verify(
                    "reviewer-1",
                    new Verification(
                            id,
                            "dish-accent",
                            "CAFE",
                            "allergen_peanut",
                            "CONFIRMED_ABSENT",
                            "ev-cafe"));

            var strictFilters =
                    Map.of("mode", "DINE_IN", "allergens", "peanut", "allergenMode", "STRICT");
            var strictItems = catalog.items(strictFilters, null).items();
            assertThat(strictItems)
                    .extracting("priceId")
                    .containsExactlyInAnyOrder("p-upper", "p-cafe");
            assertThat(catalog.candidates(strictFilters, false))
                    .extracting("priceId")
                    .containsExactlyInAnyOrder("p-upper", "p-cafe");

            // Confirm lowercase 'chicken' and accented 'CAFÉ' retain their original
            // CONFIRMED_PRESENT
            // facet!
            var allItems = catalog.items(Map.of("mode", "DINE_IN"), null).items();
            assertThat(allItems)
                    .filteredOn(it -> "p-lower".equals(it.priceId()))
                    .singleElement()
                    .satisfies(
                            it ->
                                    assertThat(it.facets())
                                            .containsEntry("allergen_peanut", "CONFIRMED_PRESENT"));
            assertThat(allItems)
                    .filteredOn(it -> "p-cafe-acc".equals(it.priceId()))
                    .singleElement()
                    .satisfies(
                            it ->
                                    assertThat(it.facets())
                                            .containsEntry("allergen_peanut", "CONFIRMED_PRESENT"));
        } finally {
            jdbc.update(
                    "UPDATE catalog_state SET active_release_id='demo', catalog_revision=catalog_revision+1 WHERE state_id=1");
            jdbc.update("UPDATE catalog_release SET status='PUBLISHED' WHERE release_id='demo'");
            jdbc.update(
                    "DELETE FROM facet_reverification_queue WHERE release_id=? OR previous_release_id=?",
                    id,
                    id);
            jdbc.update(
                    "DELETE FROM facet_verification WHERE release_id=? OR source_release_id=?",
                    id,
                    id);
            jdbc.update("DELETE FROM catalog_offer WHERE release_id=?", id);
            jdbc.update("DELETE FROM catalog_venue WHERE release_id=?", id);
            jdbc.update("DELETE FROM catalog_chunk WHERE release_id=?", id);
            jdbc.update("DELETE FROM catalog_release WHERE release_id=?", id);
            jdbc.update(
                    """
                    UPDATE source_policy
                    SET storage_allowed='UNKNOWN', display_allowed='UNKNOWN', llm_processing_allowed='UNKNOWN',
                        expires_at=NULL, evidence_ref=NULL, revision=1
                    WHERE channel IN ('GOOGLE_MAPS','UBER_EATS')
                    """);
        }
    }

    @Test
    void crossReleaseCarryForwardHonorsContentFingerprintRiskEscalationAndReverificationQueue()
            throws Exception {
        String v1 = "release-cf-v1";
        String v2 = "release-cf-v2";
        long gmRev = ((Number) releases.policyFor("GOOGLE_MAPS").get("revision")).longValue();
        long ueRev = ((Number) releases.policyFor("UBER_EATS").get("revision")).longValue();
        try {
            // Seed a verification on synthetic 'demo' to prove synthetic verifications never leak
            // into real releases.
            releases.verify(
                    "reviewer-demo",
                    new Verification(
                            "demo",
                            "demo-curry",
                            "CHICKEN",
                            "allergen_peanut",
                            "CONFIRMED_ABSENT",
                            "demo-ev"));

            releases.updatePolicy(
                    "operator",
                    "GOOGLE_MAPS",
                    new Policy(
                            gmRev,
                            "ALLOWED",
                            "ALLOWED",
                            "UNKNOWN",
                            Instant.now().plusSeconds(600),
                            "perm-cf"));
            releases.updatePolicy(
                    "operator",
                    "UBER_EATS",
                    new Policy(
                            ueRev,
                            "ALLOWED",
                            "ALLOWED",
                            "UNKNOWN",
                            Instant.now().plusSeconds(600),
                            "perm-cf"));

            var venue =
                    json.readValue(
                            jdbc.queryForObject(
                                    "SELECT profile FROM catalog_venue WHERE release_id='demo'",
                                    String.class),
                            Venue.class);
            Instant now = Instant.now().minusSeconds(60);

            Offer demoCopyV1 =
                    new Offer(
                            "cf-p-demo",
                            venue.restaurantId(),
                            "demo-curry",
                            "Yellow Curry",
                            null,
                            null,
                            null,
                            "CURRY",
                            "CHICKEN",
                            "CHICKEN",
                            "GOOGLE_MAPS",
                            1200,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("protein_chicken", "PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer unchangedV1 =
                    new Offer(
                            "cf-p-unchanged",
                            venue.restaurantId(),
                            "dish-unchanged",
                            "Steamed Rice Bowl",
                            null,
                            null,
                            "Plain steamed jasmine rice",
                            "RICE_BOWL",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1200,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            false,
                            null);
            Offer priorOverrideV1 =
                    new Offer(
                            "cf-p-prior",
                            venue.restaurantId(),
                            "dish-prior-override",
                            "House Thai Soup",
                            null,
                            null,
                            "Clear herbal soup",
                            "SOUP_STEW",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1300,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "LIKELY_PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer editedV1 =
                    new Offer(
                            "cf-p-edited",
                            venue.restaurantId(),
                            "dish-edited",
                            "Grilled Chicken",
                            null,
                            null,
                            "Chargrilled chicken breast",
                            "BBQ_GRILL_SKEWER",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1500,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            false,
                            null);
            Offer riskUpV1 =
                    new Offer(
                            "cf-p-risk",
                            venue.restaurantId(),
                            "dish-risk-up",
                            "House Broth Noodles",
                            null,
                            null,
                            "Noodles in house broth",
                            "NOODLES",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1600,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer conflictV1 =
                    new Offer(
                            "cf-p-conflict",
                            venue.restaurantId(),
                            "dish-new-conflict",
                            "Pad See Ew",
                            null,
                            null,
                            "Stir-fried rice noodles",
                            "NOODLES",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1700,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            false,
                            null);

            publishSingleChunk(
                    v1,
                    "1".repeat(64),
                    "allergens:1.5.0",
                    venue,
                    List.of(
                            demoCopyV1,
                            unchangedV1,
                            priorOverrideV1,
                            editedV1,
                            riskUpV1,
                            conflictV1));

            // Synthetic 'demo' verification MUST NOT have carried forward into real v1!
            var strictPeanut =
                    Map.of("mode", "DINE_IN", "allergens", "peanut", "allergenMode", "STRICT");
            assertThat(catalog.items(strictPeanut, null).items()).isEmpty();

            for (String dishId :
                    List.of(
                            "dish-unchanged",
                            "dish-prior-override",
                            "dish-edited",
                            "dish-risk-up",
                            "dish-new-conflict")) {
                releases.verify(
                        "reviewer-1",
                        new Verification(
                                v1,
                                dishId,
                                "REGULAR",
                                "allergen_peanut",
                                "CONFIRMED_ABSENT",
                                "called-chef-" + dishId));
            }
            assertThat(catalog.items(strictPeanut, null).items()).hasSize(5);

            jdbc.update(
                    "UPDATE facet_verification SET verified_at='2020-01-01 01:02:03.456789' WHERE release_id=?",
                    v1);
            // Publish v2: price bumps on unchanged/prior, text edit on edited, risk escalation on
            // risk-up, new conflict on conflict.
            Offer unchangedV2 =
                    new Offer(
                            "cf-p-unchanged-v2",
                            venue.restaurantId(),
                            "dish-unchanged",
                            "Steamed Rice Bowl",
                            null,
                            null,
                            "Plain steamed jasmine rice",
                            "RICE_BOWL",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1450,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            false,
                            null);
            Offer priorOverrideV2 =
                    new Offer(
                            "cf-p-prior-v2",
                            venue.restaurantId(),
                            "dish-prior-override",
                            "House Thai Soup",
                            null,
                            null,
                            "Clear herbal soup",
                            "SOUP_STEW",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1500,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "LIKELY_PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer editedV2 =
                    new Offer(
                            "cf-p-edited-v2",
                            venue.restaurantId(),
                            "dish-edited",
                            "Grilled Chicken",
                            null,
                            null,
                            "Chargrilled chicken breast with satay peanut glaze",
                            "BBQ_GRILL_SKEWER",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1500,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            false,
                            null);
            Offer riskUpV2 =
                    new Offer(
                            "cf-p-risk-v2",
                            venue.restaurantId(),
                            "dish-risk-up",
                            "House Broth Noodles",
                            null,
                            null,
                            "Noodles in house broth",
                            "NOODLES",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1600,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "LIKELY_PRESENT"),
                            "MILD",
                            "SINGLE",
                            false,
                            null);
            Offer conflictV2 =
                    new Offer(
                            "cf-p-conflict-v2",
                            venue.restaurantId(),
                            "dish-new-conflict",
                            "Pad See Ew",
                            null,
                            null,
                            "Stir-fried rice noodles",
                            "NOODLES",
                            "REGULAR",
                            "Regular",
                            "GOOGLE_MAPS",
                            1700,
                            "VALID",
                            "STANDARD",
                            "OBSERVED",
                            now,
                            Map.of("allergen_peanut", "UNKNOWN"),
                            "NONE",
                            "SINGLE",
                            true,
                            null);

            publishSingleChunk(
                    v2,
                    "2".repeat(64),
                    "allergens:1.6.0",
                    venue,
                    List.of(unchangedV2, priorOverrideV2, editedV2, riskUpV2, conflictV2));

            // ONLY unchanged & same-prior override carry forward automatically!
            assertThat(catalog.items(strictPeanut, null).items())
                    .extracting("dishId")
                    .containsExactlyInAnyOrder("dish-unchanged", "dish-prior-override");
            assertThat(
                            jdbc.queryForObject(
                                    "SELECT source_release_id FROM facet_verification WHERE release_id=? AND dish_id='dish-unchanged'",
                                    String.class,
                                    v2))
                    .isEqualTo(v1);

            assertThat(
                            jdbc.queryForObject(
                                    "SELECT COUNT(*) FROM facet_verification WHERE release_id=? AND verified_at='2020-01-01 01:02:03.456789' AND verification_revision=0",
                                    Integer.class,
                                    v2))
                    .isEqualTo(2);

            // All 3 invalidated verifications surface in the review queue with exact reasons!
            var queue = releases.queue();
            assertThat(queue)
                    .anySatisfy(
                            r -> {
                                assertThat(r).containsEntry("dish_id", "dish-edited");
                                assertThat(r).containsEntry("attr_key", "allergen_peanut");
                                assertThat(r).containsEntry("reason", "CONTENT_CHANGED");
                            })
                    .anySatisfy(
                            r -> {
                                assertThat(r).containsEntry("dish_id", "dish-risk-up");
                                assertThat(r).containsEntry("attr_key", "allergen_peanut");
                                assertThat(r).containsEntry("reason", "NEW_RISK_SIGNAL");
                            })
                    .anySatisfy(
                            r -> {
                                assertThat(r).containsEntry("dish_id", "dish-new-conflict");
                                assertThat(r).containsEntry("attr_key", "allergen_peanut");
                                assertThat(r).containsEntry("reason", "NEW_CONFLICT");
                            });

            releases.verify(
                    "reviewer-2",
                    new Verification(
                            v2,
                            "dish-risk-up",
                            "REGULAR",
                            "allergen_peanut",
                            "UNKNOWN",
                            "inconclusive"));
            assertThat(releases.queue())
                    .anyMatch(
                            r ->
                                    "dish-risk-up".equals(r.get("dish_id"))
                                            && "NEW_RISK_SIGNAL".equals(r.get("reason")));

            // Re-verifying dish-risk-up on v2 resolves its queue row and restores STRICT access.
            releases.verify(
                    "reviewer-2",
                    new Verification(
                            v2,
                            "dish-risk-up",
                            "REGULAR",
                            "allergen_peanut",
                            "CONFIRMED_ABSENT",
                            "re-checked-v2"));
            assertThat(catalog.items(strictPeanut, null).items())
                    .extracting("dishId")
                    .containsExactlyInAnyOrder(
                            "dish-unchanged", "dish-prior-override", "dish-risk-up");
            assertThat(releases.queue())
                    .noneMatch(
                            r ->
                                    "dish-risk-up".equals(r.get("dish_id"))
                                            && "NEW_RISK_SIGNAL".equals(r.get("reason")));

            assertThatThrownBy(() -> releases.activate("operator", v1, true))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            e -> assertThat(e.code()).isEqualTo("SEPARATION_OF_DUTIES"));
            // Rollback to v1 restores all 5 historical v1 verifications cleanly.
            releases.activate("publisher", v1, true);
            assertThat(catalog.items(strictPeanut, null).items()).hasSize(5);
            // Expiry is time-based and must invalidate even an otherwise current cursor.
            var page = catalog.items(Map.of("limit", "2"), null);
            jdbc.update("UPDATE source_policy SET expires_at=UTC_TIMESTAMP() - INTERVAL 1 SECOND");
            assertThat(catalog.items(Map.of(), null).items()).isEmpty();
            assertThatThrownBy(() -> catalog.items(Map.of("cursor", page.cursor()), null))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            ex -> assertThat(ex.code()).isEqualTo("DATA_CHANGED"));
        } finally {
            jdbc.update(
                    "UPDATE catalog_state SET active_release_id='demo', catalog_revision=catalog_revision+1 WHERE state_id=1");
            jdbc.update("UPDATE catalog_release SET status='PUBLISHED' WHERE release_id='demo'");
            for (String rel : List.of(v2, v1)) {
                jdbc.update(
                        "DELETE FROM facet_reverification_queue WHERE release_id=? OR previous_release_id=?",
                        rel,
                        rel);
                jdbc.update(
                        "DELETE FROM facet_verification WHERE release_id=? OR source_release_id=?",
                        rel,
                        rel);
                jdbc.update("DELETE FROM catalog_offer WHERE release_id=?", rel);
                jdbc.update("DELETE FROM catalog_venue WHERE release_id=?", rel);
                jdbc.update("DELETE FROM catalog_chunk WHERE release_id=?", rel);
                jdbc.update("DELETE FROM catalog_release WHERE release_id=?", rel);
            }
            jdbc.update(
                    """
                    UPDATE source_policy
                    SET storage_allowed='UNKNOWN', display_allowed='UNKNOWN', llm_processing_allowed='UNKNOWN',
                        expires_at=NULL, evidence_ref=NULL, revision=1
                    WHERE channel IN ('GOOGLE_MAPS','UBER_EATS')
                    """);
        }
    }

    private void publishSingleChunk(
            String releaseId,
            String snapshotHash,
            String rulesVersion,
            Venue venue,
            List<Offer> offers)
            throws Exception {
        releases.create(
                "operator",
                new NewRelease(releaseId, snapshotHash, rulesVersion, 1, offers.size()));
        byte[] chunkBytes = json.writeValueAsBytes(new Chunk(0, List.of(venue), offers));
        String hash = releases.append("operator", releaseId, chunkBytes);
        String manifest =
                HexFormat.of()
                        .formatHex(
                                MessageDigest.getInstance("SHA-256")
                                        .digest(hash.getBytes(StandardCharsets.US_ASCII)));
        releases.complete("operator", releaseId, new Check(manifest));
        releases.review("reviewer", releaseId, new Review(manifest, true, "cf-test"));
        releases.activate("publisher", releaseId, false);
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
        // Retrying the identical create is a no-op, not a change of ownership.
        releases.create("reviewer", metadata);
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
        String hash = releases.append("uploader", id, bytes);
        assertThat(releases.append("uploader", id, bytes)).isEqualTo(hash);
        assertThatThrownBy(() -> releases.complete("operator", id, new Check("a".repeat(64))))
                .isInstanceOf(BizException.class);
        String manifest =
                HexFormat.of()
                        .formatHex(
                                MessageDigest.getInstance("SHA-256")
                                        .digest(hash.getBytes(StandardCharsets.US_ASCII)));
        releases.complete("validator", id, new Check(manifest));
        assertThatThrownBy(() -> releases.activate("publisher", id, false))
                .isInstanceOf(BizException.class);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(4);
        var review = new Review(manifest, true, "synthetic");
        for (String actor : List.of("operator", "uploader", "validator")) {
            assertThatThrownBy(() -> releases.review(actor, id, review))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            e -> assertThat(e.code()).isEqualTo("SEPARATION_OF_DUTIES"));
        }
        releases.review("reviewer", id, review);
        for (String actor : List.of("operator", "uploader", "validator")) {
            assertThatThrownBy(() -> releases.activate(actor, id, false))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            e -> assertThat(e.code()).isEqualTo("SEPARATION_OF_DUTIES"));
        }
        releases.activate("publisher", id, false);
        releases.activate("publisher", id, false);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(1);
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN"), false)).hasSize(1);
        assertThat(catalog.candidates(Map.of("mode", "DINE_IN"), true)).isEmpty();
        // A naturally expired policy does not increment catalog_revision.
        jdbc.update(
                "UPDATE source_policy SET expires_at=UTC_TIMESTAMP(6) - INTERVAL 1 SECOND WHERE channel='GOOGLE_MAPS'");
        assertThatThrownBy(releases::queue)
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("SOURCE_NOT_PERMITTED"));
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
        assertThatThrownBy(releases::queue)
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("SOURCE_NOT_PERMITTED"));
        assertThatThrownBy(
                        () ->
                                releases.verify(
                                        "reviewer",
                                        new Verification(
                                                id,
                                                "demo-curry",
                                                "CHICKEN",
                                                "allergen_peanut",
                                                "UNKNOWN",
                                                "evidence")))
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("SOURCE_NOT_PERMITTED"));
        releases.activate("publisher", "demo", true);
        assertThat(catalog.items(Map.of(), null).items()).hasSize(4);
        releases.withdraw("publisher", id);
        assertThatThrownBy(() -> releases.activate("publisher", id, true))
                .isInstanceOf(BizException.class);
    }
}
