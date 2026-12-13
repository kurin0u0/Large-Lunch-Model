package com.largelunch.infra.catalog;

import static com.largelunch.domain.catalog.ReleaseData.*;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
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

    public List<Map<String, Object>> reviewQueue(String active) {
        return jdbc.queryForList(
                """
            SELECT DISTINCT dish_id,variant_key,restaurant_id,payload->>'$.dishName' AS name
            FROM catalog_offer WHERE release_id=? AND payload->'$.conflict'=TRUE
            ORDER BY dish_id,variant_key LIMIT 100
            """,
                active);
    }

    public void verify(String actor, Verification v) {
        if (!Boolean.TRUE.equals(
                jdbc.queryForObject(
                        """
            SELECT EXISTS(SELECT 1 FROM catalog_offer WHERE release_id=? AND dish_id=? AND variant_key=?)
            """,
                        Boolean.class,
                        v.releaseId(),
                        v.dishId(),
                        v.variantKey()))) throw missing();
        jdbc.update(
                """
            INSERT INTO facet_verification(release_id,dish_id,variant_key,attr_key,verified_value,verified_by,evidence_ref)
            VALUES(?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE verified_value=?,verified_by=?,evidence_ref=?,verified_at=UTC_TIMESTAMP(6)
            """,
                v.releaseId(),
                v.dishId(),
                v.variantKey(),
                v.attrKey(),
                v.verifiedValue(),
                actor,
                v.evidenceRef(),
                v.verifiedValue(),
                actor,
                v.evidenceRef());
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
