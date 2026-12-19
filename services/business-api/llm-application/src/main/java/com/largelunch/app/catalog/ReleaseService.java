package com.largelunch.app.catalog;

import static com.largelunch.domain.catalog.CatalogValidation.*;
import static com.largelunch.domain.catalog.ReleaseData.*;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.ReleaseCarryForward;
import com.largelunch.infra.catalog.ReleaseRepository;
import com.largelunch.infra.catalog.ReleaseRepository.Carried;
import com.largelunch.infra.catalog.ReleaseRepository.Invalidated;
import com.largelunch.infra.catalog.ReleaseRepository.StoredVerification;
import com.largelunch.infra.catalog.ReleaseRepository.VariantKey;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional
public class ReleaseService {
    private final ReleaseRepository repo;
    private final ObjectMapper json;
    private final Clock clock;

    public ReleaseService(ReleaseRepository repo, ObjectMapper json, Clock clock) {
        this.repo = repo;
        this.json = json;
        this.clock = clock;
    }

    @Transactional(readOnly = true)
    public List<Release> list() {
        return repo.releases();
    }

    @Transactional(readOnly = true)
    public Release release(String id) {
        return repo.release(id, false);
    }

    @Transactional(readOnly = true)
    public Map<String, Object> policyFor(String channel) {
        return repo.policy(channel);
    }

    public Map<String, Object> updatePolicy(String actor, String channel, Policy p) {
        try {
            policy(p, clock.instant());
        } catch (NullPointerException e) {
            throw invalid();
        }
        repo.lockPointer();
        if (!repo.update(channel, p)) throw conflict();
        repo.bumpRevision();
        repo.audit(
                actor,
                "SOURCE_POLICY",
                channel,
                p.storageAllowed()
                        + "/"
                        + p.displayAllowed()
                        + "/"
                        + p.llmProcessingAllowed()
                        + " "
                        + p.evidenceRef());
        return policyFor(channel);
    }

    public Release create(String actor, NewRelease metadata) {
        check(
                metadata != null
                        && id(metadata.releaseId())
                        && !"demo".equalsIgnoreCase(metadata.releaseId())
                        && hash(metadata.snapshotHash())
                        && text(metadata.rulesVersion(), 100)
                        && metadata.expectedRestaurants() > 0
                        && metadata.expectedRestaurants() <= 1000
                        && metadata.expectedOffers() > 0
                        && metadata.expectedOffers() <= 100000);
        allowed(false);
        repo.create(metadata);
        Release row = repo.release(metadata.releaseId(), true);
        if (!metadata.equals(row.source())) throw conflict();
        if (!repo.hasCreator(metadata.releaseId())) {
            repo.audit(actor, "CREATE", metadata.releaseId(), metadata.snapshotHash());
        }
        return row;
    }

    public String append(String actor, String id, byte[] payload) {
        if (payload.length > 512 * 1024)
            throw new BizException(413, "REQUEST_TOO_LARGE", "Catalog chunk exceeds 512 KiB");
        Chunk chunk;
        try {
            chunk = json.readValue(payload, Chunk.class);
            check(
                    chunk != null
                            && chunk.index() >= 0
                            && chunk.index() < 5000
                            && chunk.restaurants() != null
                            && chunk.offers() != null);
            int count = chunk.restaurants().size() + chunk.offers().size();
            check(count >= 1 && count <= 100);
            chunk.restaurants().forEach(v -> venue(v, clock.instant()));
            chunk.offers().forEach(o -> offer(o, clock.instant()));
        } catch (IOException | NullPointerException e) {
            throw invalid();
        }
        allowed(false);
        Release release = repo.release(id, true);
        String hash = sha(payload);
        List<String> existing = repo.chunkHashes(id);
        if (chunk.index() < existing.size() && existing.get(chunk.index()).equals(hash))
            return hash;
        if (!"DRAFT".equals(release.status()) || chunk.index() != existing.size()) throw conflict();
        try {
            repo.store(id, chunk, hash);
            repo.audit(actor, "UPLOAD", id, chunk.index() + " " + hash);
        } catch (DataIntegrityViolationException e) {
            throw invalid();
        }
        return hash;
    }

    public Release complete(String actor, String id, Check command) {
        check(command != null && hash(command.manifestHash()));
        allowed(false);
        Release row = repo.release(id, true);
        if (command.manifestHash().equals(row.manifestHash())) return row;
        if (!"DRAFT".equals(row.status()) || !repo.complete(row.source())) throw conflict();
        String hash =
                sha(String.join("", repo.chunkHashes(id)).getBytes(StandardCharsets.US_ASCII));
        if (!hash.equals(command.manifestHash())) throw conflict();
        repo.state(id, "VALIDATED", hash);
        repo.audit(actor, "VALIDATED", id, hash);
        return release(id);
    }

    public Release review(String actor, String id, Review command) {
        check(command != null && hash(command.manifestHash()) && text(command.note(), 240));
        Release row = repo.release(id, true);
        if (!"VALIDATED".equals(row.status()) || !command.manifestHash().equals(row.manifestHash()))
            throw conflict();
        requireIndependentActor(actor, row);
        String status = command.approved() ? "REVIEWED" : "REJECTED";
        repo.state(id, status, row.manifestHash());
        repo.audit(actor, status, id, row.manifestHash() + " " + command.note());
        return release(id);
    }

    public Release activate(String actor, String id, boolean rollback) {
        String previous = repo.lockPointer();
        Release row = repo.release(id, true);
        if (Objects.equals(previous, id)) return row;
        if (!(rollback ? "ARCHIVED" : "REVIEWED").equals(row.status())) throw conflict();
        requireIndependentActor(actor, row);
        if (!row.synthetic()) allowed(true);
        Release previousRow = previous != null ? repo.release(previous, true) : null;
        if (previousRow != null) {
            repo.state(previous, "ARCHIVED", previousRow.manifestHash());
            // Carry forward verified facets only on forward publish and never from synthetic demo
            // into a real production release.
            if (!rollback && (!previousRow.synthetic() || row.synthetic())) {
                carryForwardVerifications(actor, previous, id);
            }
        }
        repo.state(id, "PUBLISHED", row.manifestHash());
        repo.switchPointer(id);
        repo.audit(actor, rollback ? "ROLLBACK" : "PUBLISH", id, row.manifestHash());
        return release(id);
    }

    private void carryForwardVerifications(
            String actor, String previousReleaseId, String targetId) {
        final int batchSize = 500;
        StoredVerification after = null;
        int carried = 0;
        int invalidated = 0;
        while (true) {
            var batch = repo.verificationsForRelease(previousReleaseId, after, batchSize);
            if (batch.isEmpty()) break;
            var keys =
                    batch.stream()
                            .map(v -> new VariantKey(v.dishId(), v.variantKey()))
                            .distinct()
                            .toList();
            var next = repo.offersForVariants(targetId, keys);
            var previous = repo.offersForVariants(previousReleaseId, keys);
            List<Carried> accepted = new ArrayList<>();
            List<Invalidated> rejected = new ArrayList<>();
            for (StoredVerification sv : batch) {
                var key = new VariantKey(sv.dishId(), sv.variantKey());
                var offers = next.get(key);
                if (offers == null) continue;
                var decision =
                        ReleaseCarryForward.evaluate(
                                sv.attrKey(),
                                sv.verifiedValue(),
                                sv.contentFingerprint(),
                                previous.get(key),
                                offers);
                if (decision.carryForward()) {
                    accepted.add(new Carried(sv, ReleaseCarryForward.contentFingerprint(offers)));
                } else {
                    rejected.add(new Invalidated(sv, decision.invalidationReason()));
                }
            }
            repo.carryForward(targetId, previousReleaseId, accepted);
            repo.enqueueReverification(targetId, previousReleaseId, rejected);
            carried += accepted.size();
            invalidated += rejected.size();
            if (batch.size() < batchSize) break;
            after = batch.getLast();
        }
        if (carried > 0 || invalidated > 0) {
            repo.audit(
                    actor,
                    "CARRY_FORWARD",
                    targetId,
                    "from="
                            + previousReleaseId
                            + " carried="
                            + carried
                            + " invalidated="
                            + invalidated);
        }
    }

    public Release withdraw(String actor, String id) {
        String active = repo.lockPointer();
        Release row = repo.release(id, true);
        if ("WITHDRAWN".equals(row.status())) return row;
        if (!id.equals(active) && !"ARCHIVED".equals(row.status())) throw conflict();
        repo.state(id, "WITHDRAWN", row.manifestHash());
        if (id.equals(active)) repo.switchPointer(null);
        repo.audit(actor, "WITHDRAW", id, row.manifestHash());
        return release(id);
    }

    private void requireIndependentActor(String actor, Release row) {
        if (row.synthetic()) return;
        String id = row.source().releaseId();
        if (!repo.hasCreator(id) || repo.importedBy(id, actor)) {
            throw new BizException(
                    403,
                    "SEPARATION_OF_DUTIES",
                    "An independent reviewer or publisher is required");
        }
    }

    private String lockReviewTarget() {
        String active = repo.lockPointer();
        if (active != null && !repo.release(active, false).synthetic()) allowed(true);
        return active;
    }

    @Transactional(readOnly = true)
    public List<Map<String, Object>> queue() {
        return queue(0, 100);
    }

    @Transactional(readOnly = true)
    public List<Map<String, Object>> queue(int offset, int limit) {
        check(offset >= 0 && limit >= 1 && limit <= 100);
        String active = repo.activeReleaseId();
        if (active != null && !repo.release(active, false).synthetic()) allowed(true, false);
        return repo.reviewQueue(active, offset, limit);
    }

    public void verify(String actor, Verification v) {
        check(v != null);
        verifyBatch(actor, List.of(v));
    }

    public void verifyBatch(String actor, List<Verification> batch) {
        check(batch != null && !batch.isEmpty() && batch.size() <= 100);
        record FacetKey(String dish, String variant, String attribute) {}
        var keys = new HashSet<FacetKey>();
        for (Verification v : batch) {
            check(
                    v != null
                            && id(v.releaseId())
                            && id(v.dishId())
                            && text(v.variantKey(), 128)
                            && text(v.evidenceRef(), 256));
            facet(v.attrKey(), v.verifiedValue(), true);
            check(keys.add(new FacetKey(v.dishId(), v.variantKey(), v.attrKey())));
        }
        String active = lockReviewTarget();
        if (batch.stream().anyMatch(v -> !v.releaseId().equals(active))) throw conflict();
        long revision = repo.bumpVerificationRevision();
        for (Verification v : batch) {
            repo.verify(actor, v, revision);
            repo.audit(
                    actor,
                    "VERIFY",
                    active,
                    v.dishId()
                            + "/"
                            + v.variantKey()
                            + "/"
                            + v.attrKey()
                            + "/"
                            + v.verifiedValue()
                            + " "
                            + v.evidenceRef());
        }
    }

    private void allowed(boolean display) {
        allowed(display, true);
    }

    private void allowed(boolean display, boolean lock) {
        if (!repo.permitted(display, lock))
            throw new BizException(
                    403, "SOURCE_NOT_PERMITTED", "Both data sources require valid permission");
    }

    private static BizException invalid() {
        return new BizException(400, "VALIDATION_ERROR", "Invalid catalog payload");
    }

    private static BizException conflict() {
        return new BizException(
                409, "VERSION_CONFLICT", "Inconsistent release, revision or payload");
    }

    private static String sha(byte[] value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
