package com.largelunch.recommendation;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

import com.largelunch.IntegrationTest;
import com.largelunch.app.auth.*;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.app.recommendation.*;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.recommendation.*;
import com.largelunch.infra.auth.AccountStore;
import com.largelunch.infra.recommendation.*;
import java.time.Instant;
import java.util.*;
import java.util.function.Consumer;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.transaction.annotation.Transactional;

@Sql("/catalog/demo.sql")
@Transactional
class AdmissionLifecycleTest extends IntegrationTest {
    @Autowired AccountStore accounts;
    @Autowired SessionManager sessions;
    @Autowired RecommendationService service;
    @Autowired ReconciliationService receipts;
    @Autowired AdmissionLedger ledger;
    @Autowired ConversationRepository conversations;
    @Autowired CatalogService catalog;
    @Autowired TurnstileService challenges;

    private record User(Actor actor, String cookie) {
        long id() {
            return actor.userId();
        }
    }

    private User user() {
        var id = accounts.register(UUID.randomUUID() + "@example.test", "unused").id();
        var sid = UUID.randomUUID().toString();
        var cookie = com.largelunch.infra.auth.AccessTokenManager.opaque();
        accounts.insert(
                id, sid, UUID.randomUUID().toString(), cookie, Instant.now().plusSeconds(900));
        return new User(new Actor(id, sid), cookie);
    }

    private Turn turn(User u) {
        return new Turn(
                service.create(u.id(), "Lunch").id(),
                0,
                "Lunch",
                new Turn.Budget("19.00", "AUD", "MENU_SUBTOTAL"),
                Map.of("mode", "DINE_IN"),
                null);
    }

    private RecommendationService.Dispatch prepare(User u, Turn turn) {
        return service.prepare(
                u.actor(), turn.conversationId(), turn, "mock:ai_chat:" + UUID.randomUUID());
    }

    @Test
    void fiveUnsettledUsersBlockOnlyTheirOwnSlotsAndKeepTokenReservations() {
        var ids = new ArrayList<String>();
        for (int i = 0; i < 5; i++) {
            User owner = user();
            var job = prepare(owner, turn(owner));
            ledger.claim(job.id());
            ledger.close(owner.id(), job.id(), "CANCELLED");
            ids.add(job.id());
            assertThat(service.usage(owner.id())).containsEntry("active", 1L);
            assertThatThrownBy(() -> prepare(owner, turn(owner)))
                    .isInstanceOfSatisfying(
                            BizException.class,
                            e -> assertThat(e.code()).isEqualTo("USER_CONCURRENCY_LIMITED"));
        }
        assertThat(
                        ids.stream()
                                .mapToInt(
                                        id ->
                                                jdbc.queryForObject(
                                                        "SELECT reserved_tokens FROM ai_request WHERE id=? AND reconcile=1",
                                                        Integer.class,
                                                        id))
                                .sum())
                .isEqualTo(35000);
        User other = user();
        var job = prepare(other, turn(other));
        assertThat(service.status(other.id(), job.id()).state()).isEqualTo("ADMITTED");
    }

    @Test
    void preAdmissionFailureReleasesKeyWithoutErasingRateLimitAttempt() {
        var u = user();
        var busy = prepare(u, turn(u));
        var next = turn(u);
        assertThatThrownBy(() -> prepare(u, next)).isInstanceOf(BizException.class);
        ledger.close(u.id(), busy.id(), "CANCELLED");
        var retry = prepare(u, next);
        assertThat(retry.replay()).isFalse();
        assertThat(service.status(u.id(), retry.id()).state()).isEqualTo("ADMITTED");
        assertThat(
                        jdbc.queryForObject(
                                "SELECT count(*) FROM ai_request WHERE user_id=?",
                                Integer.class,
                                u.id()))
                .isEqualTo(3);
        assertThat(prepare(u, next).replay()).isTrue();
    }

    @Test
    void rotationBeforeClaimAndCompletionKeepsTheJobButNotTheOldCredentials() {
        User u = user();
        var job = prepare(u, turn(u));
        var rotated = sessions.refresh(u.cookie());
        assertThatThrownBy(() -> prepare(u, turn(u)))
                .isInstanceOfSatisfying(
                        BizException.class, e -> assertThat(e.code()).isEqualTo("SESSION_REVOKED"));
        ledger.claim(job.id());
        sessions.refresh(rotated.refresh());
        ledger.settle(job.id(), 6150, 1100);
        var c = job.candidates().getFirst();
        ledger.complete(
                u.actor(),
                job.id(),
                c,
                () -> catalog.revalidate(c, job.turn().filters(), false),
                Map.of("catalogRevision", c.catalogRevision()));
        assertThat(service.status(u.id(), job.id()).state()).isEqualTo("COMPLETED");
    }

    @Test
    void logoutOfSuccessorCancelsJobFromRotatedSession() {
        var u = user();
        var job = prepare(u, turn(u));
        ledger.claim(job.id());
        var rotated = sessions.refresh(u.cookie());
        sessions.logout(rotated.refresh());
        assertThat(service.status(u.id(), job.id()).state()).isEqualTo("CANCELLED");
        assertThatThrownBy(
                        () ->
                                ledger.complete(
                                        u.actor(),
                                        job.id(),
                                        job.candidates().getFirst(),
                                        () -> true,
                                        Map.of()))
                .isInstanceOfSatisfying(
                        BizException.class, e -> assertThat(e.code()).isEqualTo("SESSION_REVOKED"));
    }

    @Test
    void receiptLargerThanReservationIsAuditedAndActualUsageCountsAgainstBudget() {
        var u = user();
        var job = prepare(u, turn(u));
        ledger.claim(job.id());
        ledger.close(u.id(), job.id(), "PROVIDER_TIMEOUT");
        assertThatThrownBy(() -> ledger.settle(job.id(), -1, 0)).isInstanceOf(BizException.class);
        receipts.resolve(u.id(), job.id(), "provider-bill", 95000, 1200);
        assertThat(service.usage(u.id())).containsEntry("active", 0L);
        assertThat(
                        jdbc.queryForObject(
                                "SELECT input_tokens FROM ai_reconciliation WHERE request_id=?",
                                Integer.class,
                                job.id()))
                .isEqualTo(95000);
        assertThatThrownBy(() -> prepare(u, turn(u)))
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("AI_CAPACITY_EXHAUSTED"));
    }

    @Test
    void rejectsOversizedUtf8BeforeAdmission() {
        var u = user();
        var t = turn(u);
        assertThatThrownBy(
                        () ->
                                new Turn(
                                        t.conversationId(),
                                        0,
                                        "午餐".repeat(900),
                                        t.budget(),
                                        Map.of("mode", "DINE_IN"),
                                        null))
                .isInstanceOf(BizException.class);
        assertThat(conversations.find(u.id(), t.conversationId()).version()).isZero();
    }

    @Test
    void disconnectedProgressCancelsProviderOnlyOnce() {
        var u = user();
        var job = prepare(u, turn(u));
        var gateway = mock(AiGateway.class);
        var app = new RecommendationService(conversations, ledger, gateway, challenges, catalog);
        when(gateway.call(eq(job.id()), any(), any(), any(), any()))
                .thenAnswer(
                        call -> {
                            ledger.claim(job.id());
                            Consumer<String> progress = call.getArgument(4);
                            progress.accept("checking");
                            throw new AssertionError("Expected disconnect");
                        });
        var status =
                app.execute(
                        job,
                        text -> {
                            throw new IllegalStateException("disconnected");
                        });
        assertThat(status.state()).isEqualTo("CANCELLED");
        assertThat(status.reconciliationRequired()).isTrue();
        app.cancel(u.id(), job.id());
        verify(gateway, times(1)).cancel(job.id());
    }

    @Test
    void dailyAndMinuteLimitsDoNotAdmitAnExtraTurn() {
        var u = user();
        for (int i = 0; i < 5; i++) {
            var t = turn(u);
            var id = ledger.begin(u.actor(), t.conversationId(), t, "mock").id();
            ledger.close(u.id(), id, "VALIDATION_ERROR");
        }
        assertThatThrownBy(() -> prepare(u, turn(u)))
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("USER_RATE_LIMITED"));
        jdbc.update(
                """
            INSERT INTO ai_request(id,user_id,session_id,conversation_id,idempotency_key,payload_hash,
                    provider,deadline,state,created_at,bucket_date,reserved_tokens,input_tokens,output_tokens,claimed_at)
            SELECT UUID(),?,?,?,concat('daily-',n),repeat('a',64),'mock',UTC_TIMESTAMP(),'COMPLETED',
                   UTC_TIMESTAMP()-INTERVAL 2 MINUTE,UTC_DATE(),7000,20,10,UTC_TIMESTAMP()
            FROM JSON_TABLE(?, '$[*]' COLUMNS(n INT PATH '$')) j
            """,
                u.id(),
                u.actor().sessionId(),
                turn(u).conversationId(),
                java.util.stream.IntStream.rangeClosed(1, 20).boxed().toList().toString());
        jdbc.update(
                "UPDATE ai_request SET created_at=UTC_TIMESTAMP()-INTERVAL 3 MINUTE WHERE user_id=?",
                u.id());
        assertThatThrownBy(() -> prepare(u, turn(u)))
                .isInstanceOfSatisfying(
                        BizException.class,
                        e -> assertThat(e.code()).isEqualTo("USER_DAILY_QUOTA_EXCEEDED"));
    }

    @Test
    void emptyResultAndReplayUseStableSseEventsOverHttp() throws Exception {
        var u = user();
        var issued = sessions.refresh(u.cookie());
        var t = turn(u);
        var payload =
                Map.of(
                        "message",
                        "Lunch",
                        "conversationId",
                        t.conversationId(),
                        "expectedConversationVersion",
                        0,
                        "budget",
                        new Turn.Budget("0.01", "AUD", "MENU_SUBTOTAL"),
                        "filters",
                        Map.of("mode", "DINE_IN"),
                        "turnstileToken",
                        "mock:ai_chat:" + UUID.randomUUID());
        for (boolean replay : List.of(false, true)) {
            var req =
                    org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post(
                                    "/api/v1/recommendations/stream")
                            .contentType("application/json")
                            .content(json.writeValueAsBytes(payload))
                            .header("Authorization", "Bearer " + issued.token().accessToken())
                            .header("Idempotency-Key", "empty-key");
            var pending =
                    mvc.perform(req)
                            .andExpect(
                                    org.springframework.test.web.servlet.result
                                            .MockMvcResultMatchers.request()
                                            .asyncStarted())
                            .andReturn();
            var res =
                    mvc.perform(
                                    org.springframework.test.web.servlet.request
                                            .MockMvcRequestBuilders.asyncDispatch(pending))
                            .andReturn()
                            .getResponse();
            assertThat(res.getStatus()).isEqualTo(200);
            String body = res.getContentAsString();
            assertThat(body)
                    .containsSubsequence(
                            "event:status", "event:result", "NO_CANDIDATES", "event:done");
            assertThat(body.contains("replay")).isEqualTo(replay);
        }
        assertThat(service.usage(u.id())).containsEntry("requests", 0L);
    }

    @Test
    void retentionScrubsBeforeDroppingParentAndCapsEachTransaction() {
        var u = user();
        var t = turn(u);
        jdbc.update(
                """
            INSERT INTO ai_request(id,user_id,session_id,conversation_id,idempotency_key,payload_hash,provider,deadline,state,message_text)
            SELECT UUID(),?,?,?,concat('old-',n),repeat('a',64),'mock',UTC_TIMESTAMP(),'COMPLETED','synthetic'
            FROM JSON_TABLE(?, '$[*]' COLUMNS(n INT PATH '$')) j
            """,
                u.id(),
                u.actor().sessionId(),
                t.conversationId(),
                java.util.stream.IntStream.range(0, 1001).boxed().toList().toString());
        jdbc.update(
                "UPDATE conversation SET expires_at=UTC_TIMESTAMP()-INTERVAL 1 DAY WHERE id=?",
                t.conversationId());
        ledger.expire();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND message_text IS NOT NULL",
                                Integer.class,
                                u.id()))
                .isOne();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM conversation WHERE id=?",
                                Integer.class,
                                t.conversationId()))
                .isOne();
        ledger.expire();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND message_text IS NOT NULL",
                                Integer.class,
                                u.id()))
                .isZero();
        assertThat(
                        jdbc.queryForObject(
                                "SELECT COUNT(*) FROM conversation WHERE id=?",
                                Integer.class,
                                t.conversationId()))
                .isZero();
    }
}
