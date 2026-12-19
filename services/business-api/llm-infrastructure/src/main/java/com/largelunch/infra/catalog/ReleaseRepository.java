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
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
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

    public String activeReleaseId() {
        return jdbc.queryForObject(
                "SELECT active_release_id FROM catalog_state WHERE state_id=1", String.class);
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

    public boolean permitted(boolean display, boolean lock) {
        return jdbc.queryForList(
                                """
            SELECT channel FROM source_policy WHERE channel IN ('GOOGLE_MAPS','UBER_EATS') AND storage_allowed='ALLOWED'
                AND (NOT ? OR display_allowed='ALLOWED') AND expires_at > UTC_TIMESTAMP(6)
            """
                                        + (lock ? " FOR SHARE" : ""),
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

    public List<Map<String, Object>> reviewQueue(String active, int offset, int limit) {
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
                SELECT o.dish_id, o.variant_key, MIN(o.restaurant_id) AS restaurant_id,
                       MIN(o.payload->>'$.dishName') AS name,
                       NULL AS attr_key,
                       'CONFLICT' AS reason,
                       NULL AS previous_verified_value,
                       1 AS priority
                FROM catalog_offer o
                WHERE o.release_id = ? AND o.payload->'$.conflict' = TRUE
                  AND NOT EXISTS (
                    SELECT 1 FROM facet_verification v WHERE v.release_id=o.release_id
                      AND v.dish_id=o.dish_id AND v.variant_key=o.variant_key
                      AND v.source_release_id IS NULL AND v.verified_value <> 'UNKNOWN'
                  )
                GROUP BY o.dish_id, o.variant_key
            ) queue_rows
            ORDER BY priority, dish_id, variant_key, attr_key
            LIMIT ? OFFSET ?
            """,
                active,
                active,
                limit,
                offset);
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

    public record VariantKey(String dishId, String variantKey) {}

    public Map<VariantKey, List<CatalogData.Offer>> offersForVariants(
            String releaseId, List<VariantKey> keys) {
        if (keys.isEmpty()) return Map.of();
        var parameters = new ArrayList<String>();
        parameters.add(releaseId);
        for (VariantKey key : keys) {
            parameters.add(key.dishId());
            parameters.add(key.variantKey());
        }
        String tuples = String.join(",", Collections.nCopies(keys.size(), "(?,?)"));
        return jdbc
                .query(
                        "SELECT payload FROM catalog_offer WHERE release_id=? AND (dish_id,variant_key) IN ("
                                + tuples
                                + ")",
                        (rs, n) -> parseOffer(rs.getString(1)),
                        parameters.toArray())
                .stream()
                .collect(Collectors.groupingBy(o -> new VariantKey(o.dishId(), o.variantKey())));
    }

    public List<StoredVerification> verificationsForRelease(
            String releaseId, StoredVerification after, int size) {
        String seek = after == null ? "" : " AND (dish_id,variant_key,attr_key)>(?,?,?)";
        Object[] params =
                after == null
                        ? new Object[] {releaseId, size}
                        : new Object[] {
                            releaseId, after.dishId(), after.variantKey(), after.attrKey(), size
                        };
        return jdbc.query(
                """
            SELECT dish_id, variant_key, attr_key, verified_value, verified_by, evidence_ref,
                   source_release_id, content_fingerprint, verified_at
            FROM facet_verification
            WHERE release_id=?
            """
                        + seek
                        + " ORDER BY dish_id, variant_key, attr_key LIMIT ?",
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
                params);
    }

    public record Carried(StoredVerification verification, String fingerprint) {}

    public record Invalidated(StoredVerification verification, String reason) {}

    // Multi-row statements avoid a round trip per facet even on drivers without batch rewriting.
    public void carryForward(String target, String previous, List<Carried> rows) {
        if (rows.isEmpty()) return;
        String values = String.join(",", Collections.nCopies(rows.size(), "(?,?,?,?,?,?,?,?,?,?)"));
        var parameters = new ArrayList<Object>();
        for (Carried row : rows) {
            var sv = row.verification();
            Collections.addAll(
                    parameters,
                    target,
                    sv.dishId(),
                    sv.variantKey(),
                    sv.attrKey(),
                    sv.verifiedValue(),
                    sv.verifiedBy(),
                    sv.evidenceRef(),
                    sv.sourceReleaseId() == null ? previous : sv.sourceReleaseId(),
                    row.fingerprint(),
                    time(sv.verifiedAt()));
        }
        jdbc.update(
                """
            INSERT INTO facet_verification(
                release_id, dish_id, variant_key, attr_key, verified_value, verified_by,
                evidence_ref, source_release_id, content_fingerprint, verified_at
            ) VALUES
            """
                        + values,
                parameters.toArray());
    }

    public void enqueueReverification(String target, String previous, List<Invalidated> rows) {
        if (rows.isEmpty()) return;
        String values =
                String.join(",", Collections.nCopies(rows.size(), "(?,?,?,?,?,?,?,'PENDING')"));
        var parameters = new ArrayList<Object>();
        for (Invalidated row : rows) {
            var sv = row.verification();
            Collections.addAll(
                    parameters,
                    target,
                    sv.dishId(),
                    sv.variantKey(),
                    sv.attrKey(),
                    previous,
                    sv.verifiedValue(),
                    row.reason());
        }
        jdbc.update(
                """
            INSERT INTO facet_reverification_queue(
                release_id, dish_id, variant_key, attr_key, previous_release_id,
                previous_verified_value, invalidation_reason, status
            ) VALUES
            """
                        + values,
                parameters.toArray());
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
        if ("UNKNOWN".equals(v.verifiedValue())) return;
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
