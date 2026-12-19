package com.largelunch.infra.catalog;

import static com.largelunch.domain.catalog.ReleaseData.*;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.CatalogData;
import com.largelunch.domain.catalog.ReleaseCarryForward;
import java.io.IOException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class ReleaseRepository {
    private static final String RELEASE_SQL =
            """
            SELECT release_id,snapshot_hash,rules_version,expected_restaurants,expected_offers,status,
                   manifest_hash,is_synthetic FROM catalog_release
            """;
    private static final RowMapper<Release> MAPPING =
            (rs, num) ->
                    new Release(
                            new NewRelease(
                                    rs.getString(1),
                                    rs.getString(2),
                                    rs.getString(3),
                                    rs.getInt(4),
                                    rs.getInt(5)),
                            rs.getString(6),
                            rs.getString(7),
                            rs.getBoolean(8));
    private final JdbcTemplate jdbc;
    private final ObjectMapper json;

    public ReleaseRepository(JdbcTemplate jdbc, ObjectMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    public List<Release> releases() {
        return jdbc.query(RELEASE_SQL + " ORDER BY created_at DESC LIMIT 100", MAPPING);
    }

    public Release release(String id, boolean lock) {
        return jdbc
                .query(
                        RELEASE_SQL + " WHERE release_id=?" + (lock ? " FOR UPDATE" : ""),
                        MAPPING,
                        id)
                .stream()
                .findFirst()
                .orElseThrow(ReleaseRepository::missing);
    }

    public void create(NewRelease data) {
        jdbc.update(
                """
            INSERT INTO catalog_release(release_id,snapshot_hash,rules_version,expected_restaurants,expected_offers)
            VALUES(?,?,?,?,?) ON DUPLICATE KEY UPDATE release_id=release_id
            """,
                data.releaseId(),
                data.snapshotHash(),
                data.rulesVersion(),
                data.expectedRestaurants(),
                data.expectedOffers());
    }

    public boolean hasCreator(String id) {
        return Boolean.TRUE.equals(
                jdbc.queryForObject(
                        "SELECT EXISTS(SELECT 1 FROM catalog_audit WHERE target_id=? AND action_type='CREATE')",
                        Boolean.class,
                        id));
    }

    public boolean importedBy(String id, String actor) {
        return Boolean.TRUE.equals(
                jdbc.queryForObject(
                        """
            SELECT EXISTS(SELECT 1 FROM catalog_audit WHERE target_id=? AND actor=?
                AND action_type IN ('CREATE','UPLOAD','VALIDATED'))
            """,
                        Boolean.class,
                        id,
                        actor));
    }

    public void audit(String actor, String action, String target, String detail) {
        jdbc.update(
                "INSERT INTO catalog_audit(actor,action_type,target_id,detail) VALUES(?,?,?,?)",
                actor,
                action,
                target,
                detail);
    }

    public void state(String id, String status, String manifest) {
        jdbc.update(
                "UPDATE catalog_release SET status=?, manifest_hash=? WHERE release_id=?",
                status,
                manifest,
                id);
    }

    public String lockPointer() {
        return jdbc.queryForObject(
                "SELECT active_release_id FROM catalog_state WHERE state_id=1 FOR UPDATE",
                String.class);
    }

    public void switchPointer(String id) {
        jdbc.update(
                "UPDATE catalog_state SET active_release_id=?,catalog_revision=catalog_revision+1 WHERE state_id=1",
                id);
    }

    public void bumpRevision() {
        jdbc.update(
                "UPDATE catalog_state SET catalog_revision=catalog_revision+1 WHERE state_id=1");
    }

    public long bumpVerificationRevision() {
        jdbc.update(
                "UPDATE catalog_state SET verification_revision=verification_revision+1 WHERE state_id=1");
        return jdbc.queryForObject(
                "SELECT verification_revision FROM catalog_state WHERE state_id=1", Long.class);
    }

    public List<String> chunkHashes(String id) {
        return jdbc.queryForList(
                "SELECT content_hash FROM catalog_chunk WHERE release_id=? ORDER BY chunk_index",
                String.class,
                id);
    }

    public void store(String id, Chunk chunk, String hash) {
        jdbc.update(
                "INSERT INTO catalog_chunk(release_id,chunk_index,content_hash) VALUES(?,?,?)",
                id,
                chunk.index(),
                hash);
        if (!chunk.restaurants().isEmpty()) {
            jdbc.batchUpdate(
                    "INSERT INTO catalog_venue(release_id,restaurant_id,profile) VALUES(?,?,?)",
                    chunk.restaurants(),
                    100,
                    (ps, v) -> {
                        ps.setString(1, id);
                        ps.setString(2, v.restaurantId());
                        ps.setString(3, document(v));
                    });
        }
        if (!chunk.offers().isEmpty()) {
            jdbc.batchUpdate(
                    """
                INSERT INTO catalog_offer(release_id,restaurant_id,price_id,dish_id,variant_key,channel,dish_type,
                price_status,price_cents,eligible_from,eligible_until,observed_at,fresh_until,payload)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                    chunk.offers(),
                    100,
                    (ps, o) -> {
                        ps.setString(1, id);
                        ps.setString(2, o.restaurantId());
                        ps.setString(3, o.priceId());
                        ps.setString(4, o.dishId());
                        ps.setString(5, o.variantKey());
                        ps.setString(6, o.channel());
                        ps.setString(7, o.dishType());
                        ps.setString(8, o.priceStatus());
                        ps.setObject(9, o.priceCents());
                        ps.setObject(10, o.eligibleFrom());
                        ps.setObject(11, o.eligibleUntil());
                        ps.setTimestamp(12, Timestamp.from(o.observedAt()));
                        ps.setTimestamp(13, time(o.freshUntil()));
                        ps.setString(14, document(o));
                    });
        }
    }

    public boolean complete(NewRelease release) {
        return Boolean.TRUE.equals(
                jdbc.queryForObject(
                        """
            SELECT (SELECT COUNT(*) FROM catalog_venue WHERE release_id=?)=?
               AND (SELECT COUNT(*) FROM catalog_offer WHERE release_id=?)=?
               AND NOT EXISTS (SELECT dish_id FROM catalog_offer WHERE release_id=?
                   GROUP BY dish_id HAVING COUNT(DISTINCT restaurant_id)>1)
            """,
                        Boolean.class,
                        release.releaseId(),
                        release.expectedRestaurants(),
                        release.releaseId(),
                        release.expectedOffers(),
                        release.releaseId()));
    }

    public boolean permitted(boolean display) {
        return jdbc.queryForList(
                                """
            SELECT channel FROM source_policy WHERE channel IN ('GOOGLE_MAPS','UBER_EATS') AND storage_allowed='ALLOWED'
                AND (NOT ? OR display_allowed='ALLOWED') AND expires_at > UTC_TIMESTAMP(6) FOR SHARE
            """,
                                String.class,
                                display)
                        .size()
                == 2;
    }

    public Map<String, Object> policy(String channel) {
        return jdbc
                .queryForList(
                        """
            SELECT channel,storage_allowed,display_allowed,llm_processing_allowed,expires_at,evidence_ref,revision
            FROM source_policy WHERE channel=?
            """,
                        channel)
                .stream()
                .findFirst()
                .orElseThrow(ReleaseRepository::missing);
    }

    public boolean update(String channel, Policy policy) {
        return jdbc.update(
                        """
            UPDATE source_policy SET storage_allowed=?,display_allowed=?,llm_processing_allowed=?,expires_at=?,
                evidence_ref=?,revision=revision+1 WHERE channel=? AND revision=?
            """,
                        policy.storageAllowed(),
                        policy.displayAllowed(),
                        policy.llmProcessingAllowed(),
                        time(policy.expiresAt()),
                        policy.evidenceRef(),
                        channel,
                        policy.expectedRevision())
                == 1;
    }

    public record StoredVerification(
            String dishId,
            String variantKey,
            String attrKey,
            String verifiedValue,
            String verifiedBy,
            String evidenceRef,
            String sourceReleaseId,
            String contentFingerprint,
            Instant verifiedAt) {}

    public List<Map<String, Object>> reviewQueue(String active) {
        if (active == null) {
            return List.of();
        }
        return jdbc.queryForList(
                """
            SELECT dish_id, variant_key, restaurant_id, name, attr_key, reason, previous_verified_value
            FROM (
                SELECT q.dish_id, q.variant_key,
                       MIN(o.restaurant_id) AS restaurant_id,
                       MIN(o.payload->>'$.dishName') AS name,
                       q.attr_key,
                       q.invalidation_reason AS reason,
                       q.previous_verified_value,
                       0 AS priority
                FROM facet_reverification_queue q
                JOIN catalog_offer o
                  ON o.release_id = q.release_id AND o.dish_id = q.dish_id AND o.variant_key = q.variant_key
                WHERE q.release_id = ? AND q.status = 'PENDING'
                GROUP BY q.dish_id, q.variant_key, q.attr_key, q.invalidation_reason, q.previous_verified_value
                UNION ALL
                SELECT DISTINCT o.dish_id, o.variant_key, o.restaurant_id,
                       o.payload->>'$.dishName' AS name,
                       NULL AS attr_key,
                       'CONFLICT' AS reason,
                       NULL AS previous_verified_value,
                       1 AS priority
                FROM catalog_offer o
                WHERE o.release_id = ? AND o.payload->'$.conflict' = TRUE
            ) queue_rows
            ORDER BY priority, dish_id, variant_key, attr_key
            LIMIT 100
            """,
                active,
                active);
    }

    public List<CatalogData.Offer> offersForVariant(
            String releaseId, String dishId, String variantKey) {
        return jdbc.query(
                """
            SELECT payload FROM catalog_offer
            WHERE release_id=? AND dish_id=? AND variant_key=?
            ORDER BY price_id
            """,
                (rs, num) -> parseOffer(rs.getString(1)),
                releaseId,
                dishId,
                variantKey);
    }

    public List<StoredVerification> verificationsForRelease(String releaseId) {
        return jdbc.query(
                """
            SELECT dish_id, variant_key, attr_key, verified_value, verified_by, evidence_ref,
                   source_release_id, content_fingerprint, verified_at
            FROM facet_verification
            WHERE release_id=?
            ORDER BY dish_id, variant_key, attr_key
            """,
                (rs, num) ->
                        new StoredVerification(
                                rs.getString(1),
                                rs.getString(2),
                                rs.getString(3),
                                rs.getString(4),
                                rs.getString(5),
                                rs.getString(6),
                                rs.getString(7),
                                rs.getString(8),
                                rs.getTimestamp(9).toInstant()),
                releaseId);
    }

    public int carryForwardVerification(
            String targetReleaseId,
            StoredVerification sv,
            String originReleaseId,
            String contentFingerprint) {
        return jdbc.update(
                """
            INSERT IGNORE INTO facet_verification(
                release_id, dish_id, variant_key, attr_key, verified_value, verified_by,
                evidence_ref, source_release_id, content_fingerprint, verified_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
                targetReleaseId,
                sv.dishId(),
                sv.variantKey(),
                sv.attrKey(),
                sv.verifiedValue(),
                sv.verifiedBy(),
                sv.evidenceRef(),
                originReleaseId,
                contentFingerprint,
                time(sv.verifiedAt()));
    }

    public void enqueueReverification(
            String targetReleaseId,
            StoredVerification sv,
            String previousReleaseId,
            String reason) {
        jdbc.update(
                """
            INSERT INTO facet_reverification_queue(
                release_id, dish_id, variant_key, attr_key, previous_release_id,
                previous_verified_value, invalidation_reason, status
            ) VALUES (?,?,?,?,?,?,?,'PENDING')
            ON DUPLICATE KEY UPDATE
                previous_release_id = VALUES(previous_release_id),
                previous_verified_value = VALUES(previous_verified_value),
                invalidation_reason = VALUES(invalidation_reason),
                status = 'PENDING',
                resolved_at = NULL,
                resolved_by = NULL
            """,
                targetReleaseId,
                sv.dishId(),
                sv.variantKey(),
                sv.attrKey(),
                previousReleaseId,
                sv.verifiedValue(),
                reason);
    }

    public void verify(String actor, Verification v, long revision) {
        List<CatalogData.Offer> offers =
                offersForVariant(v.releaseId(), v.dishId(), v.variantKey());
        if (offers.isEmpty()) throw missing();
        String fp = ReleaseCarryForward.contentFingerprint(offers);
        jdbc.update(
                """
            INSERT INTO facet_verification(
                release_id,dish_id,variant_key,attr_key,verified_value,verified_by,evidence_ref,
                source_release_id,content_fingerprint,verification_revision
            ) VALUES(?,?,?,?,?,?,?,NULL,?,?)
            ON DUPLICATE KEY UPDATE
                verified_value=?,verified_by=?,evidence_ref=?,source_release_id=NULL,
                content_fingerprint=?,verification_revision=?,verified_at=UTC_TIMESTAMP(6)
            """,
                v.releaseId(),
                v.dishId(),
                v.variantKey(),
                v.attrKey(),
                v.verifiedValue(),
                actor,
                v.evidenceRef(),
                fp,
                revision,
                v.verifiedValue(),
                actor,
                v.evidenceRef(),
                fp,
                revision);
        jdbc.update(
                """
            UPDATE facet_reverification_queue
            SET status='RESOLVED', resolved_at=UTC_TIMESTAMP(6), resolved_by=?
            WHERE release_id=? AND dish_id=? AND variant_key=? AND attr_key=? AND status='PENDING'
            """,
                actor,
                v.releaseId(),
                v.dishId(),
                v.variantKey(),
                v.attrKey());
    }

    private CatalogData.Offer parseOffer(String payload) {
        try {
            return json.readValue(payload, CatalogData.Offer.class);
        } catch (IOException e) {
            throw new IllegalStateException("Invalid stored catalog offer JSON", e);
        }
    }

    private String document(Object value) {
        try {
            return json.writeValueAsString(value);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Invalid catalog record", e);
        }
    }

    private static Timestamp time(Instant t) {
        return t == null ? null : Timestamp.from(t);
    }

    private static BizException missing() {
        return new BizException(404, "NOT_FOUND", "No such catalog record");
    }
}
