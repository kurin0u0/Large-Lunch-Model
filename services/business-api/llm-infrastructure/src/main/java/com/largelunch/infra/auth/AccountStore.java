package com.largelunch.infra.auth;

import static com.largelunch.infra.auth.AccessTokenManager.digest;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Repository;

@Repository
public class AccountStore {
    public record Account(
            long id, String email, String passwordHash, boolean emailVerified, String status) {}

    public record Session(
            String sessionId,
            String family,
            Instant expiresAt,
            boolean revoked,
            boolean replaced) {}

    private final JdbcClient db;

    public AccountStore(JdbcClient db) {
        this.db = db;
    }

    public Optional<Account> find(String email) {
        return db.sql(
                        "SELECT id,email,password_hash,email_verified,status FROM users WHERE email=?")
                .param(email)
                .query(Account.class)
                .optional();
    }

    public Optional<Account> lock(long userId) {
        return db.sql(
                        "SELECT id,email,password_hash,email_verified,status FROM users WHERE id=? FOR UPDATE")
                .param(userId)
                .query(Account.class)
                .optional();
    }

    public Optional<Account> activeSession(long userId, String sessionId) {
        return db.sql(
                        """
            SELECT u.id,u.email,u.password_hash,u.email_verified,u.status
            FROM auth_session s JOIN users u ON u.id=s.user_id
            WHERE s.session_id=? AND s.user_id=? AND s.revoked_at IS NULL AND s.expires_at>UTC_TIMESTAMP(6)
            """)
                .params(sessionId, userId)
                .query(Account.class)
                .optional();
    }

    public List<String> roles(long userId) {
        return db.sql("SELECT role_code FROM user_role WHERE user_id=? ORDER BY role_code")
                .param(userId)
                .query(String.class)
                .list();
    }

    public Account register(String email, String hash) {
        db.sql("INSERT INTO users (email,password_hash,email_verified) VALUES (?,?,true)")
                .params(email, hash)
                .update();
        Account account = find(email).orElseThrow();
        db.sql("INSERT INTO user_role (user_id,role_code) VALUES (?,'ROLE_USER')")
                .param(account.id())
                .update();
        audit(account.id(), account.id(), "REGISTER");
        return account;
    }

    public void reset(long userId, String hash) {
        db.sql(
                        """
            UPDATE users SET password_hash=?,token_valid_after=UTC_TIMESTAMP(6),revision=revision+1 WHERE id=?
            """)
                .params(hash, userId)
                .update();
        audit(userId, userId, "PASSWORD_RESET");
    }

    public void verify(long userId) {
        db.sql("UPDATE users SET email_verified=true,revision=revision+1 WHERE id=?")
                .param(userId)
                .update();
        audit(userId, userId, "EMAIL_VERIFIED");
    }

    public void disable(long actorId, long userId) {
        db.sql(
                        """
            UPDATE users SET status='DISABLED',token_valid_after=UTC_TIMESTAMP(6),revision=revision+1 WHERE id=?
            """)
                .param(userId)
                .update();
        audit(actorId, userId, "ACCOUNT_DISABLED");
    }

    public void insert(
            long userId, String sessionId, String family, String raw, Instant expiresAt) {
        db.sql(
                        """
            INSERT INTO auth_session(session_id,user_id,token_family_id,refresh_token_hash,expires_at)
            VALUES (?,?,?,?,?)
            """)
                .params(sessionId, userId, family, digest(raw), Timestamp.from(expiresAt))
                .update();
    }

    public Optional<Long> owner(String raw) {
        if (raw == null || raw.length() != 43) return Optional.empty();
        return db.sql("SELECT user_id FROM auth_session WHERE refresh_token_hash=?")
                .param(digest(raw))
                .query(Long.class)
                .optional();
    }

    /**
     * Always lock the user first so rotations, password changes and replay revocations serialize.
     */
    public Optional<Session> lockSession(long userId, String raw) {
        return db.sql(
                        """
            SELECT session_id,token_family_id,expires_at,revoked_at IS NOT NULL,replaced_by_session_id IS NOT NULL
            FROM auth_session WHERE user_id=? AND refresh_token_hash=? FOR UPDATE
            """)
                .params(userId, digest(raw))
                .query(
                        (rs, row) ->
                                new Session(
                                        rs.getString(1),
                                        rs.getString(2),
                                        rs.getTimestamp(3).toInstant(),
                                        rs.getBoolean(4),
                                        rs.getBoolean(5)))
                .optional();
    }

    public void rotate(String oldId, String newId) {
        db.sql(
                        "UPDATE auth_session SET revoked_at=UTC_TIMESTAMP(6),replaced_by_session_id=? WHERE session_id=?")
                .params(newId, oldId)
                .update();
    }

    public List<String> revokeFamily(long userId, String family) {
        var active =
                db.sql(
                                "SELECT session_id FROM auth_session WHERE user_id=? AND token_family_id=? AND revoked_at IS NULL")
                        .params(userId, family)
                        .query(String.class)
                        .list();
        db.sql(
                        """
            UPDATE auth_session SET revoked_at=UTC_TIMESTAMP(6)
            WHERE user_id=? AND token_family_id=? AND revoked_at IS NULL
            """)
                .params(userId, family)
                .update();
        return active;
    }

    public void revokeAll(long userId) {
        db.sql(
                        "UPDATE auth_session SET revoked_at=UTC_TIMESTAMP(6) WHERE user_id=? AND revoked_at IS NULL")
                .param(userId)
                .update();
    }

    public void audit(long subjectId, long actorId, String event) {
        db.sql("INSERT INTO security_audit (user_id,actor_id,event_type) VALUES (?,?,?)")
                .params(subjectId, actorId, event)
                .update();
    }

    @Scheduled(cron = "0 30 3 * * *", zone = "UTC")
    public void pruneExpired() {
        db.sql(
                        "DELETE FROM auth_session WHERE expires_at<UTC_TIMESTAMP(6)-INTERVAL 1 DAY LIMIT 10000")
                .update();
    }
}
