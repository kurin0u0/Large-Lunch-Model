package com.largelunch.app.auth;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.largelunch.common.error.BizException;
import com.largelunch.infra.auth.AccessTokenManager;
import com.largelunch.infra.auth.AccountStore;
import com.largelunch.infra.auth.AccountStore.Account;
import com.largelunch.infra.auth.AuthRedisManager;
import com.largelunch.infra.auth.AuthSettings;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class SessionManager {
    private static final int REFRESH_GRACE_SECONDS = 15;

    public record ProfileVO(long id, String email, boolean emailVerified, List<String> roles) {}

    public record TokenVO(String accessToken, long expiresIn, ProfileVO user) {}

    public record Issued(TokenVO token, @JsonIgnore String refresh, long cookieSeconds) {}

    public record Principal(ProfileVO user, String sessionId) {}

    private final AccountStore accounts;
    private final AccessTokenManager tokens;
    private final AuthRedisManager cache;
    private final AuthSettings settings;
    private final TransactionTemplate tx;
    private final ApplicationEventPublisher events;
    private final Clock clock;

    public SessionManager(
            AccountStore accounts,
            AccessTokenManager tokens,
            AuthRedisManager cache,
            AuthSettings settings,
            TransactionTemplate tx,
            ApplicationEventPublisher events,
            Clock clock) {
        this.accounts = accounts;
        this.tokens = tokens;
        this.cache = cache;
        this.settings = settings;
        this.tx = tx;
        this.events = events;
        this.clock = clock;
    }

    public boolean local() {
        return settings.local();
    }

    public boolean secureCookie() {
        return settings.secure();
    }

    public List<String> origins() {
        return settings.origins();
    }

    public boolean internal(String token) {
        return settings.internal(token);
    }

    public Principal authenticate(String raw) {
        var identity = tokens.verify(raw);
        // A miss can also mean a Redis restart or a failed cache write. Recheck both session and
        // roles.
        if (cache.revoked(identity)) throw revoked();
        var account =
                accounts.activeSession(identity.userId(), identity.sessionId())
                        .orElseThrow(this::revoked);
        return new Principal(profile(account), identity.sessionId());
    }

    private ProfileVO profile(Account account) {
        if (!"ACTIVE".equals(account.status()))
            throw new BizException(403, "ACCOUNT_DISABLED", "Account disabled");
        return new ProfileVO(
                account.id(),
                account.email(),
                account.emailVerified(),
                accounts.roles(account.id()));
    }

    Issued create(Account account) {
        return issue(
                account,
                UUID.randomUUID().toString(),
                UUID.randomUUID().toString(),
                clock.instant().plus(settings.refreshDays, ChronoUnit.DAYS));
    }

    private Issued issue(Account account, String sid, String family, Instant expiresAt) {
        ProfileVO profile = profile(account);
        Instant now = clock.instant();
        long remaining = ChronoUnit.SECONDS.between(now, expiresAt);
        if (remaining < 1) throw revoked();
        long ttl = Math.min(settings.accessSeconds, remaining);
        String refresh = AccessTokenManager.opaque();
        accounts.insert(account.id(), sid, family, refresh, expiresAt);
        String access = tokens.issue(account.id(), sid, profile.roles(), now.plusSeconds(ttl));
        return new Issued(new TokenVO(access, ttl, profile), refresh, remaining);
    }

    public Issued refresh(String raw) {
        long userId = accounts.owner(raw).orElseThrow(this::revoked);
        record Rotation(Issued issued, List<String> revoked) {}
        var rotation =
                tx.execute(
                        status -> {
                            Account account = accounts.lock(userId).orElseThrow(this::revoked);
                            var session =
                                    accounts.lockSession(userId, raw).orElseThrow(this::revoked);
                            if (!clock.instant().isBefore(session.expiresAt())) throw revoked();
                            if (session.replaced()) {
                                // A parallel tab may still hold the previous cookie. Never reissue
                                // credentials or extend the grace period from a retired session.
                                if (accounts.recentRotationWithActiveFamily(
                                        session.sessionId(), REFRESH_GRACE_SECONDS)) {
                                    throw new BizException(
                                            401,
                                            "REFRESH_RETRY",
                                            "Wait for the ongoing refresh before retrying");
                                }
                                var revoked = accounts.revokeFamily(userId, session.family());
                                if (!revoked.isEmpty())
                                    accounts.audit(userId, userId, "REFRESH_REPLAY");
                                return new Rotation(
                                        null,
                                        revoked); // Commit the revocation before returning 401.
                            }
                            if (session.revoked()) throw revoked();
                            String sid = UUID.randomUUID().toString();
                            accounts.rotate(session.sessionId(), sid);
                            return new Rotation(
                                    issue(account, sid, session.family(), session.expiresAt()),
                                    List.of());
                        });
        if (rotation.issued() == null) {
            rotation.revoked().forEach(sid -> notifyRevocation(userId, sid));
            throw revoked();
        }
        return rotation.issued();
    }

    public void logout(String raw) {
        accounts.owner(raw)
                .ifPresent(
                        userId -> {
                            List<String> revoked =
                                    tx.execute(
                                            status -> {
                                                accounts.lock(userId).orElseThrow(this::revoked);
                                                var session = accounts.lockSession(userId, raw);
                                                if (session.isEmpty()) return List.of();
                                                var ids =
                                                        accounts.revokeFamily(
                                                                userId, session.get().family());
                                                if (!ids.isEmpty())
                                                    accounts.audit(userId, userId, "LOGOUT");
                                                return ids;
                                            });
                            revoked.forEach(sid -> notifyRevocation(userId, sid));
                        });
    }

    void notifyRevocation(long userId, String sessionId) {
        cache.revoke(userId, sessionId, clock.instant());
        events.publishEvent(new AccountRevoked(userId, sessionId));
    }

    private BizException revoked() {
        return new BizException(401, "SESSION_REVOKED", "Sign in again");
    }
}
