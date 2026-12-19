package com.largelunch.infra.recommendation;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.recommendation.*;
import com.largelunch.infra.catalog.CatalogMapper;
import java.util.*;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

@Repository
public class ConversationRepository {
    private static final RowMapper<Conversation> ROW =
            (rs, row) ->
                    new Conversation(
                            rs.getString("id"),
                            rs.getString("title"),
                            rs.getLong("version"),
                            rs.getTimestamp("created_at").toInstant(),
                            rs.getTimestamp("expires_at").toInstant());
    private final JdbcClient db;
    private final ObjectMapper json;
    private final CatalogMapper catalog;

    public ConversationRepository(JdbcClient db, ObjectMapper json, CatalogMapper catalog) {
        this.db = db;
        this.json = json;
        this.catalog = catalog;
    }

    public static BizException missing() {
        return new BizException(404, "NOT_FOUND", "Resource not found");
    }

    public String encode(Object value) {
        try {
            return json.writeValueAsString(value);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private Map<String, Object> decode(String value) {
        if (value == null) return null;
        try {
            return json.readValue(value, new TypeReference<>() {});
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    // Archived results retain their usage ledger, but their source data may no longer be visible.
    private static boolean visible(Map<String, Object> result, CatalogMapper.State active) {
        if (result == null) return true;
        if (result.size() == 2
                && ("NO_CANDIDATES".equals(result.get("emptyReason"))
                        || "STRICT_NO_VERIFIED_DATA".equals(result.get("emptyReason")))
                && List.of().equals(result.get("items"))) return true;
        return active != null
                && result.get("catalogRevision") instanceof Number revision
                && revision.longValue() == active.revision();
    }

    public Conversation create(long user, String title) {
        String id = UUID.randomUUID().toString();
        db.sql(
                        """
            INSERT INTO conversation(id,user_id,title,expires_at)
            VALUES(?,?,?,UTC_TIMESTAMP(6) + INTERVAL 30 DAY)
            """)
                .params(id, user, title)
                .update();
        return find(user, id);
    }

    public Conversation find(long user, String id) {
        return db.sql(
                        """
            SELECT id,title,version,created_at,expires_at FROM conversation
            WHERE user_id=? AND id=? AND expires_at>UTC_TIMESTAMP(6)
            """)
                .params(user, id)
                .query(ROW)
                .optional()
                .orElseThrow(ConversationRepository::missing);
    }

    public List<Conversation> list(long user, String cursor, int limit) {
        if (limit < 1 || limit > 50) throw Turn.invalid();
        if (!cursor.isBlank()) find(user, cursor);
        return db.sql(
                        """
            SELECT id,title,version,created_at,expires_at FROM conversation
            WHERE user_id=? AND expires_at>UTC_TIMESTAMP(6)
              AND (?='' OR (created_at,id)<(SELECT created_at,id FROM conversation WHERE id=? AND user_id=?))
            ORDER BY created_at DESC,id DESC LIMIT ?
            """)
                .params(user, cursor, cursor, user, limit)
                .query(ROW)
                .list();
    }

    // Compare only the variant stored in this result. Rows predating V11 start at revision 0.
    private static final String REVIEW_CHANGED =
            """
        EXISTS(SELECT 1 FROM facet_verification v JOIN catalog_state s ON s.active_release_id=v.release_id
        WHERE s.state_id=1 AND v.dish_id=a.result_json->>'$.dishId'
          AND v.variant_key=a.result_json->>'$.variantKey'
          AND v.verification_revision>COALESCE(CAST(a.result_json->>'$.verificationRevision' AS UNSIGNED),0))
        """;

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public List<Map<String, Object>> history(long user, String id, long before) {
        var active = catalog.active(false);
        return db.sql(
                        """
            SELECT id,turn_version,message_text,state,result_json,%s FROM ai_request a
            WHERE user_id=? AND conversation_id=? AND turn_version<? AND message_text IS NOT NULL
            ORDER BY turn_version DESC LIMIT 50
            """
                                .formatted(REVIEW_CHANGED))
                .params(user, id, before)
                .query(
                        (rs, row) -> {
                            Map<String, Object> entry = new LinkedHashMap<>();
                            entry.put("requestId", rs.getString(1));
                            entry.put("version", rs.getLong(2));
                            entry.put("message", rs.getString(3));
                            entry.put("state", rs.getString(4));
                            var result = decode(rs.getString(5));
                            entry.put(
                                    "result",
                                    !rs.getBoolean(6) && visible(result, active) ? result : null);
                            return entry;
                        })
                .list()
                .reversed();
    }

    public List<String> context(long user, String id) {
        return db.sql(
                        """
            SELECT message_text FROM ai_request WHERE user_id=? AND conversation_id=?
                AND state='COMPLETED' AND message_text IS NOT NULL
            ORDER BY turn_version DESC LIMIT 12
            """)
                .params(user, id)
                .query(String.class)
                .list()
                .reversed();
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public RequestStatus status(long user, String id) {
        var row =
                db.sql(
                                """
            SELECT a.id,a.state,a.turn_version,a.error_code,a.reconcile,a.result_json,%s
            FROM ai_request a JOIN conversation c ON c.id=a.conversation_id
            WHERE a.user_id=? AND a.id=? AND c.expires_at>UTC_TIMESTAMP(6)
            """
                                        .formatted(REVIEW_CHANGED))
                        .params(user, id)
                        .query(
                                (rs, n) ->
                                        new RequestStatus(
                                                rs.getString(1),
                                                rs.getString(2),
                                                rs.getObject(3, Long.class),
                                                rs.getBoolean(7) ? "DATA_CHANGED" : rs.getString(4),
                                                rs.getBoolean(5),
                                                rs.getBoolean(7) ? null : decode(rs.getString(6))))
                        .optional()
                        .orElseThrow(ConversationRepository::missing);
        if (row.result() == null || visible(row.result(), catalog.active(false))) return row;
        return new RequestStatus(
                row.requestId(),
                row.state(),
                row.conversationVersion(),
                "DATA_CHANGED",
                row.reconciliationRequired(),
                null);
    }
}
