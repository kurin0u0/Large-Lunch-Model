package com.largelunch.recommendation;

import static org.assertj.core.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.largelunch.IntegrationTest;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.app.catalog.ReleaseService;
import com.largelunch.app.recommendation.RecommendationService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.ReleaseData.Verification;
import com.largelunch.domain.recommendation.*;
import com.largelunch.infra.auth.AccountStore;
import com.largelunch.infra.recommendation.AdmissionLedger;
import java.time.Instant;
import java.util.*;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.test.context.jdbc.Sql;

@Sql("/catalog/demo.sql")
class AdmissionTest extends IntegrationTest {
    @Autowired com.largelunch.app.recommendation.ReconciliationService receipts;
    @Autowired AdmissionLedger ledger;
    @Autowired RecommendationService service;
    @Autowired AccountStore accounts;
    @Autowired CatalogService catalog;
    @Autowired ReleaseService releases;
    Actor actor;
    Turn turn;
    long user;

    @BeforeEach
    void setup() {
        user = accounts.register(UUID.randomUUID() + "@example.test", "unused").id();
        actor = new Actor(user, UUID.randomUUID().toString());
        accounts.insert(
                user,
                actor.sessionId(),
                UUID.randomUUID().toString(),
                UUID.randomUUID().toString(),
                Instant.now().plusSeconds(600));
        turn = command(service.create(user, "Lunch").id(), "12.00");
    }

    Turn command(String id, String amount) {
        return new Turn(
                id,
                0,
                "A quick lunch",
                new Turn.Budget(amount, "AUD", "MENU_SUBTOTAL"),
                Map.of("mode", "DINE_IN"),
                null);
    }

    RecommendationService.Dispatch prepare(Turn input) {
        return service.prepare(actor, "req", input, "mock:ai_chat:" + UUID.randomUUID());
    }

    @Test
    void strictDoesNotBlameMissingEvidenceForImpossibleBudget() {
        var strict =
                new Turn(
                        turn.conversationId(),
                        0,
                        turn.message(),
                        new Turn.Budget("1", "AUD", "MENU_SUBTOTAL"),
                        Map.of("mode", "DINE_IN", "allergens", "fish", "allergenMode", "STRICT"),
                        null);
        var job = prepare(strict);
        assertThat(service.status(user, job.id()).result())
                .containsEntry("emptyReason", "NO_CANDIDATES");
    }

    @Test
    void unrelatedReviewKeepsCursorAndClaimWhileSelectedReviewHidesSavedResult() {
        var page = catalog.items(Map.of("limit", "1"), null);
        var job = prepare(turn);
        var selected = job.candidates().getFirst();
        releases.verify(
                "123",
                new Verification("demo", "demo-curry", "PORK", "protein_pork", "PRESENT", "test"));
        assertThat(catalog.items(Map.of("cursor", page.cursor()), null).items()).hasSize(3);
        service.claim(job.id());
        service.settle(job.id(), 10, 2);
        ledger.complete(
                actor,
                job.id(),
                selected,
                () -> catalog.revalidate(selected, turn.filters(), false),
                Map.of(
                        "dishId",
                        selected.dishId(),
                        "variantKey",
                        selected.variantKey(),
                        "catalogRevision",
                        selected.catalogRevision(),
                        "verificationRevision",
                        selected.verificationRevision()));
        assertThat(service.status(user, job.id()).result()).isNotNull();
        releases.verify(
                "123",
                new Verification(
                        "demo",
                        selected.dishId(),
                        selected.variantKey(),
                        "protein_pork",
                        "PRESENT",
                        "test"));
        var replay =
                service.execute(
                        service.prepare(actor, "req", turn, null),
                        ignored -> fail("No provider call"));
        assertThat(replay.result()).isNull();
        assertThat(replay.errorCode()).isEqualTo("DATA_CHANGED");
        assertThat(
                        json.valueToTree(service.detail(user, turn.conversationId(), 5))
                                .at("/turns/0/result")
                                .isNull())
                .isTrue();
        assertThat(service.usage(user)).containsEntry("requests", 1L);
    }

    @Test
    void strictEmptyHasAnExplanationAndDoesNotReserveBudget() {
        var strict =
                new Turn(
                        turn.conversationId(),
                        0,
                        turn.message(),
                        turn.budget(),
                        Map.of("mode", "DINE_IN", "allergens", "fish", "allergenMode", "STRICT"),
                        null);
        var job = prepare(strict);
        assertThat(service.status(user, job.id()).result())
                .containsEntry("emptyReason", "STRICT_NO_VERIFIED_DATA");
        assertThat(service.usage(user)).containsEntry("requests", 0L);
    }

    @Test
    void isolationAndNoCandidates() {
        assertThat(service.list(user, "", 10)).hasSize(1);
        assertThat(service.list(user, turn.conversationId(), 10)).isEmpty();
        assertThatThrownBy(() -> service.detail(user + 1, turn.conversationId(), 5))
                .isInstanceOf(BizException.class);
        var job = prepare(command(turn.conversationId(), "1.20"));
        var result = service.status(user, job.id());
        assertThat(result.state()).isEqualTo("COMPLETED");
        assertThat(result.result()).containsEntry("emptyReason", "NO_CANDIDATES");
        assertThat(service.usage(user)).containsEntry("requests", 0L);
        assertThat(service.detail(user, turn.conversationId(), 5)).containsKey("turns");
        assertThatThrownBy(() -> service.status(user + 1, job.id()))
                .isInstanceOf(BizException.class);
        assertThatThrownBy(
                        () ->
                                service.prepare(
                                        actor, "other", turn, "mock:ai_chat:" + UUID.randomUUID()))
                .isInstanceOf(BizException.class)
                .hasMessageContaining("Reload");
        assertThat(service.cancel(user, job.id()).state()).isEqualTo("COMPLETED");
    }

    @Test
    void oneClaimAndNoRechargingAfterCancellation() {
        var job = prepare(turn);
        assertThat(service.prepare(actor, "req", turn, null).replay()).isTrue();
        assertThatThrownBy(() -> prepare(command(turn.conversationId(), "20.00")))
                .isInstanceOf(BizException.class);
        service.claim(job.id());
        assertThatThrownBy(() -> service.claim(job.id())).isInstanceOf(BizException.class);
        assertThat(service.cancel(user, job.id()).reconciliationRequired()).isTrue();
        assertThat(service.usage(user)).containsEntry("active", 1L);
        service.settle(job.id(), 100, 10);
        service.settle(job.id(), 100, 10);
        assertThatThrownBy(() -> service.settle(job.id(), 100, 11))
                .isInstanceOf(BizException.class);
        assertThat(service.usage(user)).containsEntry("active", 0L).containsEntry("requests", 1L);
        assertThat(service.status(user, job.id()).state()).isEqualTo("CANCELLED");
    }

    @Test
    void staleRevisionAndInventedOffersCannotBeSaved() {
        var job = prepare(turn);
        var selected = job.candidates().getFirst();
        assertThat(turn.select(job.candidates(), selected.priceId(), 1)).isEqualTo(selected);
        assertThatThrownBy(() -> turn.select(job.candidates(), "fabricated", 1))
                .isInstanceOf(BizException.class);
        assertThatThrownBy(() -> turn.select(job.candidates(), selected.priceId(), 2))
                .isInstanceOf(BizException.class);
        service.claim(job.id());
        service.settle(job.id(), 10, 3);
        jdbc.update(
                "UPDATE catalog_state SET catalog_revision=catalog_revision+1 WHERE state_id=1");
        assertThatThrownBy(() -> ledger.complete(actor, job.id(), selected, () -> true, Map.of()))
                .isInstanceOf(BizException.class)
                .hasMessageContaining("Menu");
        ledger.close(user, job.id(), "DATA_CHANGED");
        assertThat(service.status(user, job.id()).errorCode()).isEqualTo("DATA_CHANGED");
        assertThat(service.usage(user)).containsEntry("requests", 1L);
    }

    @Test
    void abandonedBeforeClaimReleasesQuotaAndHistoryExpires() {
        var job = prepare(turn);
        jdbc.update(
                "UPDATE ai_request SET deadline=UTC_TIMESTAMP()-INTERVAL 1 SECOND WHERE id=?",
                job.id());
        ledger.expire();
        assertThat(service.usage(user)).containsEntry("requests", 0L).containsEntry("active", 0L);
        assertThatThrownBy(() -> ledger.claim(job.id())).isInstanceOf(BizException.class);
        jdbc.update(
                "UPDATE conversation SET expires_at=UTC_TIMESTAMP()-INTERVAL 1 SECOND WHERE id=?",
                turn.conversationId());
        ledger.expire();
        assertThat(service.list(user, "", 10)).isEmpty();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT message_text FROM ai_request WHERE id=?",
                                String.class,
                                job.id()))
                .isNull();
    }

    @Test
    void midnightPreservesSlotAndReceiptInOriginalBucket() {
        var job = prepare(turn);
        ledger.claim(job.id());
        jdbc.update(
                "UPDATE ai_request SET bucket_date=UTC_DATE()-INTERVAL 1 DAY,deadline=UTC_TIMESTAMP()-INTERVAL 1 SECOND WHERE id=?",
                job.id());
        ledger.expire();
        assertThat(service.usage(user)).containsEntry("active", 1L).containsEntry("requests", 0L);
        ledger.settle(job.id(), 300, 3);
        assertThat(service.usage(user)).containsEntry("active", 0L).containsEntry("requests", 0L);
        assertThat(
                        jdbc.queryForObject(
                                "SELECT input_tokens FROM ai_request WHERE id=? AND bucket_date<UTC_DATE()",
                                Integer.class,
                                job.id()))
                .isEqualTo(300);
    }

    @Test
    void revokedBeforeClaimIsRejected() {
        var job = prepare(turn);
        accounts.revokeAll(user);
        assertThatThrownBy(() -> ledger.claim(job.id())).isInstanceOf(BizException.class);
        ledger.close(user, job.id(), "CANCELLED");
        assertThat(service.usage(user)).containsEntry("requests", 0L);
    }

    @Test
    void revisionChangeBeforeClaimBlocksDispatch() {
        var job = prepare(turn);
        jdbc.update(
                "UPDATE catalog_state SET catalog_revision=catalog_revision+1 WHERE state_id=1");
        assertThatThrownBy(() -> ledger.claim(job.id()))
                .isInstanceOfSatisfying(
                        BizException.class, ex -> assertThat(ex.code()).isEqualTo("DATA_CHANGED"));
        ledger.close(user, job.id(), "DATA_CHANGED");
        assertThat(service.usage(user)).containsEntry("requests", 0L).containsEntry("active", 0L);
    }

    @Test
    @org.springframework.transaction.annotation.Transactional
    void externalClaimNeedsProcessingPermissionEvenWithDisplayPermission() {
        var id = ledger.begin(actor, "paid", turn, "openai").id();
        var choices = catalog.recommendationPool(turn.filters(), false);
        ledger.admit(actor, id, turn, "openai", choices);
        // Simulate a mixed-source release with the same revision. Only inference is denied.
        jdbc.update("UPDATE catalog_release SET is_synthetic=0 WHERE release_id='demo'");
        jdbc.update(
                """
                UPDATE source_policy SET storage_allowed='ALLOWED',display_allowed='ALLOWED',
                    llm_processing_allowed='UNKNOWN',expires_at=UTC_TIMESTAMP()+INTERVAL 1 DAY
                """);
        assertThatThrownBy(() -> ledger.claim(id))
                .isInstanceOfSatisfying(
                        BizException.class, ex -> assertThat(ex.code()).isEqualTo("DATA_CHANGED"));
        assertThat(
                        jdbc.queryForObject(
                                "SELECT claimed_at FROM ai_request WHERE id=?", Instant.class, id))
                .isNull();
    }

    @Test
    void revisionChangeHidesStatusAndHistoryWithoutReversingCharge() {
        var job = prepare(turn);
        var item = job.candidates().getFirst();
        service.claim(job.id());
        service.settle(job.id(), 100, 30);
        ledger.complete(
                actor,
                job.id(),
                item,
                () -> true,
                Map.of("catalogRevision", item.catalogRevision(), "dishName", item.dishName()));
        assertThat(service.status(user, job.id()).result())
                .containsEntry("dishName", item.dishName());
        assertThat(
                        json.valueToTree(service.detail(user, turn.conversationId(), 5))
                                .at("/turns/0/result/dishName")
                                .asText())
                .isEqualTo(item.dishName());

        jdbc.update(
                "UPDATE catalog_state SET catalog_revision=catalog_revision+1 WHERE state_id=1");
        var hidden = service.status(user, job.id());
        assertThat(hidden.result()).isNull();
        assertThat(hidden.errorCode()).isEqualTo("DATA_CHANGED");
        assertThat(service.usage(user)).containsEntry("requests", 1L).containsEntry("active", 0L);
        assertThat(
                        json.valueToTree(service.detail(user, turn.conversationId(), 5))
                                .at("/turns/0/result")
                                .isNull())
                .isTrue();
    }

    @Test
    void manualReceiptRequiresEvidenceAndCannotOverwriteUsage() {
        var job = prepare(turn);
        service.claim(job.id());
        ledger.close(user, job.id(), "PROVIDER_TIMEOUT");
        assertThat(receipts.pending()).contains(job.id());
        receipts.resolve(user, job.id(), "provider-ref-123", 80, 20);
        receipts.resolve(user, job.id(), "provider-ref-123", 80, 20);
        assertThat(receipts.pending()).doesNotContain(job.id());
        assertThatThrownBy(() -> receipts.resolve(user, job.id(), "provider-ref-124", 20, 20))
                .isInstanceOf(BizException.class);
        assertThat(service.status(user, job.id()).state()).isEqualTo("FAILED");
        assertThat(
                        jdbc.queryForObject(
                                "SELECT input_tokens FROM ai_reconciliation WHERE request_id=?",
                                Integer.class,
                                job.id()))
                .isEqualTo(80);
    }

    @Test
    @org.springframework.security.test.context.support.WithMockUser(roles = "OPERATOR")
    void operatorCannotReconcileUsage() throws Exception {
        mvc.perform(
                        org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get(
                                "/api/v1/admin/ai-requests/unsettled"))
                .andExpect(status().isForbidden());
    }

    @Test
    void sizeAndInternalAuthentication() throws Exception {
        mvc.perform(post("/api/v1/recommendations/stream").content(new byte[32769]))
                .andExpect(status().isPayloadTooLarge());
        mvc.perform(post("/internal/v1/ai-requests/unknown/claim"))
                .andExpect(status().isUnauthorized());
    }
}
