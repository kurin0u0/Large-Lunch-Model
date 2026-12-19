package com.largelunch.infra.recommendation;

import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.recommendation.*;
import com.largelunch.infra.catalog.CatalogMapper;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.time.LocalDate;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

/**
 * Serialize just the check/reserve step on one InnoDB row. READ COMMITTED makes the counts observe
 * reservations from the previous lock holder. No network calls here.
 */
@Repository
@Transactional(isolation = Isolation.READ_COMMITTED)
public class AdmissionLedger {
    private static final int RESERVATION = 6000 + 1000;
    private final JdbcClient db;
    private final ConversationRepository conversations;
    private final CatalogMapper catalog;

    @Value("${AI_MAX_ACTIVE_PER_USER:1}")
    private int userSlots;

    @Value("${AI_MAX_ACTIVE_GLOBAL:5}")
    private int globalSlots;

    @Value("${AI_MAX_ACTIVE_PER_PROVIDER:5}")
    private int providerSlots;

    @Value("${AI_REQUESTS_PER_USER_PER_MINUTE:5}")
    private int attempts;

    @Value("${AI_REQUESTS_PER_USER_PER_DAY:20}")
    private int daily;

    @Value("${AI_TOKENS_GLOBAL_PER_DAY:100000}")
    private int tokens;

    public AdmissionLedger(
            JdbcClient db, ConversationRepository conversations, CatalogMapper catalog) {
        this.db = db;
        this.conversations = conversations;
        this.catalog = catalog;
    }

    private long count(String sql, Object... args) {
        return db.sql(sql).params(args).query(Long.class).single();
    }

    private void lockIdentity(Actor actor, boolean inFlight) {
        boolean verified =
                db.sql("SELECT email_verified FROM users WHERE id=? AND status='ACTIVE' FOR UPDATE")
                        .param(actor.userId())
                        .query(Boolean.class)
                        .optional()
                        .orElseThrow(
                                () ->
                                        new BizException(
                                                403, "ACCOUNT_DISABLED", "Account unavailable"));
        if (!verified)
            throw new BizException(403, "EMAIL_VERIFICATION_REQUIRED", "Verify your email first");
        if (db.sql(
                        """
            SELECT live.session_id FROM auth_session original JOIN auth_session live
              ON original.user_id=live.user_id AND original.token_family_id=live.token_family_id
            WHERE original.user_id=? AND original.session_id=?
              AND (original.session_id=live.session_id OR (? AND original.replaced_by_session_id IS NOT NULL))
              AND live.revoked_at IS NULL AND live.expires_at>UTC_TIMESTAMP(6)
            LIMIT 1 FOR SHARE
            """)
                .params(actor.userId(), actor.sessionId(), inFlight)
                .query(String.class)
                .optional()
                .isEmpty())
            throw new BizException(401, "SESSION_REVOKED", "Session no longer active");
    }

    private String hash(Turn turn, String provider) {
        try {
            var input = provider + "\n" + conversations.encode(turn);
            return HexFormat.of()
                    .formatHex(
                            MessageDigest.getInstance("SHA-256")
                                    .digest(input.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    public record Ticket(String id, boolean replay) {}

    public Ticket begin(Actor actor, String key, Turn turn, String provider) {
        if (key == null || !key.matches("[A-Za-z0-9._:-]{1,128}")) throw Turn.invalid();
        lockIdentity(actor, false);
        var existing =
                db.sql(
                                "SELECT id,payload_hash,provider FROM ai_request WHERE user_id=? AND idempotency_key=?")
                        .params(actor.userId(), key)
                        .query(
                                (rs, n) -> {
                                    if (!rs.getString(2).equals(hash(turn, rs.getString(3))))
                                        throw new BizException(
                                                409,
                                                "IDEMPOTENCY_CONFLICT",
                                                "Key already used with different input");
                                    return new Ticket(rs.getString(1), true);
                                })
                        .optional();
        if (existing.isPresent()) return existing.get();
        conversations.find(actor.userId(), turn.conversationId());
        if (count(
                        "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND created_at>UTC_TIMESTAMP(6)-INTERVAL 60 SECOND",
                        actor.userId())
                >= attempts) throw new BizException(429, "USER_RATE_LIMITED", "Too many attempts");
        String id = UUID.randomUUID().toString();
        db.sql(
                        """
            INSERT INTO ai_request(id,user_id,session_id,conversation_id,idempotency_key,payload_hash,provider,deadline)
            VALUES (?,?,?,?,?,?,?,UTC_TIMESTAMP(6)+INTERVAL 90 SECOND)
            """)
                .params(
                        id,
                        actor.userId(),
                        actor.sessionId(),
                        turn.conversationId(),
                        key,
                        hash(turn, provider),
                        provider)
                .update();
        return new Ticket(id, false);
    }

    public void admit(Actor actor, String id, Turn turn, String provider, Candidate.Pool pool) {
        var choices = pool.items();
        lockIdentity(actor, true);
        long version =
                db.sql(
                                """
            SELECT version FROM conversation WHERE id=? AND user_id=? AND expires_at>UTC_TIMESTAMP(6) FOR UPDATE
            """)
                        .params(turn.conversationId(), actor.userId())
                        .query(Long.class)
                        .optional()
                        .orElseThrow(ConversationRepository::missing);
        if (count(
                        "SELECT COUNT(*) FROM ai_request WHERE conversation_id=? AND state IN ('ADMITTED','RUNNING')",
                        turn.conversationId())
                != 0) throw new BizException(409, "CONVERSATION_BUSY", "Turn in progress");
        if (turn.expectedConversationVersion() != version)
            throw new BizException(409, "VERSION_CONFLICT", "Reload conversation");
        int changed;
        if (choices.isEmpty()) {
            changed =
                    db.sql(
                                    """
                UPDATE ai_request SET state='COMPLETED',message_text=?,turn_version=?,result_json=?
                WHERE id=? AND user_id=? AND state='PENDING' AND deadline>UTC_TIMESTAMP(6)
                """)
                            .params(
                                    turn.message(),
                                    version + 1,
                                    conversations.encode(
                                            Map.of(
                                                    "items",
                                                    List.of(),
                                                    "emptyReason",
                                                    pool.emptyReason())),
                                    id,
                                    actor.userId())
                            .update();
        } else {
            LocalDate day =
                    db.sql("SELECT UTC_DATE() FROM admission_gate WHERE gate_id=1 FOR UPDATE")
                            .query(LocalDate.class)
                            .single();
            checkLimits(actor.userId(), provider, day);
            changed =
                    db.sql(
                                    """
                UPDATE ai_request SET state='ADMITTED',message_text=?,turn_version=?,bucket_date=?,
                    reserved_tokens=?,candidate_snapshot=?
                WHERE id=? AND user_id=? AND state='PENDING' AND deadline>UTC_TIMESTAMP(6)
                """)
                            .params(
                                    turn.message(),
                                    version + 1,
                                    day,
                                    RESERVATION,
                                    conversations.encode(choices),
                                    id,
                                    actor.userId())
                            .update();
        }
        if (changed != 1) throw expired();
        db.sql("UPDATE conversation SET version=version+1 WHERE id=?")
                .param(turn.conversationId())
                .update();
    }

    private void checkLimits(long user, String provider, LocalDate day) {
        String active = "SELECT COUNT(*) FROM ai_request WHERE state IN ('ADMITTED','RUNNING')";
        // An uncertain charge holds the owner's slot and token reserve, not a live provider worker.
        if (count(
                        "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND (state IN ('ADMITTED','RUNNING') OR reconcile=1)",
                        user)
                >= userSlots)
            throw new BizException(429, "USER_CONCURRENCY_LIMITED", "Another request is active");
        if (count(active) >= globalSlots
                || count(active + " AND provider=?", provider) >= providerSlots)
            throw new BizException(503, "AI_CAPACITY_EXHAUSTED", "No available AI slots");
        if (count("SELECT COUNT(*) FROM ai_request WHERE user_id=? AND bucket_date=?", user, day)
                >= daily)
            throw new BizException(429, "USER_DAILY_QUOTA_EXCEEDED", "Daily allowance exhausted");
        if (count(
                                """
            SELECT COALESCE(SUM(COALESCE(input_tokens+output_tokens,reserved_tokens)),0)
            FROM ai_request WHERE bucket_date=?
            """,
                                day)
                        + RESERVATION
                > tokens)
            throw new BizException(503, "AI_CAPACITY_EXHAUSTED", "Daily AI capacity exhausted");
    }

    public Map<String, Object> usage(long user) {
        var day = db.sql("SELECT UTC_DATE()").query(LocalDate.class).single();
        return Map.of(
                "requests",
                count(
                        "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND bucket_date=?",
                        user,
                        day),
                "limit",
                daily,
                "reset_at",
                day.plusDays(1) + "T00:00:00Z",
                "active",
                count(
                        "SELECT COUNT(*) FROM ai_request WHERE user_id=? AND (state IN ('ADMITTED','RUNNING') OR reconcile=1)",
                        user));
    }

    public void claim(String id) {
        // Read the immutable snapshot first. Keep the same lock order as complete() and
        // serialize with source-policy changes, publication, withdrawal and facet reviews.
        record Scope(Actor actor, boolean external, long revision) {}
        var scope =
                db.sql(
                                """
            SELECT user_id,session_id,provider,candidate_snapshot->>'$[0].catalogRevision'
            FROM ai_request WHERE id=? AND state='ADMITTED'
            """)
                        .param(id)
                        .query(
                                (rs, n) ->
                                        new Scope(
                                                new Actor(rs.getLong(1), rs.getString(2)),
                                                !"mock".equals(rs.getString(3)),
                                                rs.getLong(4)))
                        .optional()
                        .orElseThrow(AdmissionLedger::expired);
        lockIdentity(scope.actor(), true);
        long revision =
                count("SELECT catalog_revision FROM catalog_state WHERE state_id=1 FOR SHARE");
        // Permission expiry alone does not increment catalog_revision.
        var active = catalog.active(scope.external());
        if (active == null || revision != scope.revision() || active.revision() != revision)
            throw new BizException(409, "DATA_CHANGED", "Menu or source permission changed");
        if (db.sql(
                                """
            UPDATE ai_request SET state='RUNNING',claimed_at=UTC_TIMESTAMP(6)
            WHERE id=? AND state='ADMITTED' AND deadline>UTC_TIMESTAMP(6)
            """)
                        .param(id)
                        .update()
                != 1) throw expired();
    }

    public List<String> unsettledIds() {
        return db.sql(
                        "SELECT id FROM ai_request WHERE reconcile=1 ORDER BY created_at,id LIMIT 100")
                .query(String.class)
                .list();
    }

    public boolean lockUnsettled(String id) {
        return db.sql("SELECT reconcile FROM ai_request WHERE id=? FOR UPDATE")
                .param(id)
                .query(Boolean.class)
                .optional()
                .orElse(false);
    }

    public void settle(String id, int input, int output) {
        if (input < 0 || output < 0) throw Turn.invalid();
        // An exact retry is safe. A conflicting receipt cannot overwrite a previous settlement.
        int rows =
                db.sql(
                                """
            UPDATE ai_request SET input_tokens=?,output_tokens=?,reconcile=0
            WHERE id=? AND claimed_at IS NOT NULL AND input_tokens IS NULL
            """)
                        .params(input, output, id)
                        .update();
        if (rows == 1 && (input > 6000 || output > 1000)) {
            org.slf4j.LoggerFactory.getLogger(AdmissionLedger.class)
                    .warn("Provider usage above estimate input={} output={}", input, output);
        }
        if (rows == 0
                && count(
                                "SELECT COUNT(*) FROM ai_request WHERE id=? AND input_tokens=? AND output_tokens=?",
                                id,
                                input,
                                output)
                        != 1)
            throw new BizException(
                    409, "USAGE_CONFLICT", "No matching claim or conflicting receipt");
    }

    public void complete(
            Actor actor,
            String id,
            Candidate candidate,
            BooleanSupplier valid,
            Map<String, Object> result) {
        lockIdentity(actor, true);
        long revision =
                count("SELECT catalog_revision FROM catalog_state WHERE state_id=1 FOR SHARE");
        if (revision != candidate.catalogRevision() || !valid.getAsBoolean())
            throw new BizException(409, "DATA_CHANGED", "Menu or source permission changed");
        if (db.sql(
                                """
            UPDATE ai_request SET state='COMPLETED',result_json=? WHERE id=? AND user_id=?
            AND state='RUNNING' AND input_tokens IS NOT NULL AND deadline>UTC_TIMESTAMP(6)
            """)
                        .params(conversations.encode(result), id, actor.userId())
                        .update()
                != 1) throw expired();
    }

    public boolean close(long user, String id, String code) {
        return db.sql(
                                """
            UPDATE ai_request SET idempotency_key=IF(state='PENDING' AND turn_version IS NULL AND claimed_at IS NULL AND ?<>'CANCELLED',NULL,idempotency_key),
                state=?,error_code=?,reconcile=(claimed_at IS NOT NULL AND input_tokens IS NULL),
                bucket_date=IF(claimed_at IS NULL,NULL,bucket_date),reserved_tokens=IF(claimed_at IS NULL,NULL,reserved_tokens)
            WHERE user_id=? AND id=? AND state IN ('PENDING','ADMITTED','RUNNING')
            """)
                        .params(
                                code,
                                "CANCELLED".equals(code) ? "CANCELLED" : "FAILED",
                                code,
                                user,
                                id)
                        .update()
                == 1;
    }

    public List<String> outstanding(long user, String session) {
        return db.sql(
                        """
            SELECT a.id FROM ai_request a WHERE a.user_id=? AND a.state IN ('PENDING','ADMITTED','RUNNING')
              AND (?='' OR EXISTS (
                SELECT 1 FROM auth_session original JOIN auth_session revoked
                  ON original.user_id=revoked.user_id AND original.token_family_id=revoked.token_family_id
                WHERE original.user_id=a.user_id AND original.session_id=a.session_id AND revoked.session_id=?))
            """)
                .params(user, session, session)
                .query(String.class)
                .list();
    }

    public void expire() {
        // A separate transaction-scoped row lock lets busy replicas skip this tick safely.
        if (db.sql("SELECT gate_id FROM ai_cleanup_gate WHERE gate_id=1 FOR UPDATE SKIP LOCKED")
                .query(Integer.class)
                .optional()
                .isEmpty()) return;
        db.sql(
                        """
            UPDATE ai_request SET idempotency_key=IF(state='PENDING' AND turn_version IS NULL AND claimed_at IS NULL,NULL,idempotency_key),
                state='FAILED',error_code='PROVIDER_TIMEOUT',
                reconcile=(claimed_at IS NOT NULL AND input_tokens IS NULL),
                bucket_date=IF(claimed_at IS NULL,NULL,bucket_date),reserved_tokens=IF(claimed_at IS NULL,NULL,reserved_tokens)
            WHERE deadline<=UTC_TIMESTAMP(6) AND state IN ('PENDING','ADMITTED','RUNNING')
            ORDER BY deadline,id LIMIT 1000
            """)
                .update();
        db.sql(
                        """
            UPDATE ai_request SET message_text=NULL,result_json=NULL,candidate_snapshot=NULL
            WHERE message_text IS NOT NULL AND conversation_id IN
                (SELECT id FROM conversation WHERE expires_at<=UTC_TIMESTAMP(6))
            LIMIT 1000
            """)
                .update();
        // Do not drop a parent before every turn in an unusually long conversation is scrubbed.
        db.sql(
                        """
            DELETE FROM conversation WHERE expires_at<=UTC_TIMESTAMP(6)
              AND NOT EXISTS (SELECT 1 FROM ai_request a WHERE a.conversation_id=conversation.id AND a.message_text IS NOT NULL)
            ORDER BY expires_at,id LIMIT 1000
            """)
                .update();
        db.sql(
                        """
            DELETE FROM ai_request WHERE created_at<UTC_TIMESTAMP(6)-INTERVAL 90 DAY AND reconcile=0
            ORDER BY created_at,id LIMIT 1000
            """)
                .update();
    }

    private static BizException expired() {
        return new BizException(409, "REQUEST_INACTIVE", "Request is no longer active");
    }
}
