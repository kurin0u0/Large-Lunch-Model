package com.largelunch.app.auth;

import com.largelunch.common.error.BizException;
import com.largelunch.domain.auth.Credentials;
import com.largelunch.domain.auth.Credentials.Purpose;
import com.largelunch.infra.auth.AccountStore;
import com.largelunch.infra.auth.AccountStore.Account;
import com.largelunch.infra.auth.AuthRedisManager;
import com.largelunch.infra.auth.EmailCodeSender;
import java.security.SecureRandom;
import java.util.Locale;
import java.util.UUID;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class AuthService {
    private final BCryptPasswordEncoder passwords = new BCryptPasswordEncoder(11);
    private final String dummyHash = passwords.encode(UUID.randomUUID().toString());
    private final SecureRandom random = new SecureRandom();
    private final SessionManager sessions;
    private final AccountStore accounts;
    private final TurnstileService turnstile;
    private final EmailCodeSender mail;
    private final AuthRedisManager redis;
    private final TransactionTemplate tx;

    public AuthService(
            SessionManager sessions,
            AccountStore accounts,
            TurnstileService turnstile,
            EmailCodeSender mail,
            AuthRedisManager redis,
            TransactionTemplate tx) {
        this.sessions = sessions;
        this.accounts = accounts;
        this.turnstile = turnstile;
        this.mail = mail;
        this.redis = redis;
        this.tx = tx;
    }

    public void sendCode(String email, Purpose purpose, String token, String ip) {
        turnstile.verify(token, "auth_email_code");
        String code = String.format(Locale.ROOT, "%06d", random.nextInt(1_000_000));
        var reservation = redis.issue(email, purpose, ip, code);
        // Same path for registered and unknown addresses. Only the mailbox owner can read the code.
        try {
            mail.send(email, purpose, code);
        } catch (BizException failure) {
            redis.refund(reservation);
            throw failure;
        }
    }

    public SessionManager.Issued register(
            String email, String password, String code, String token) {
        validate(password);
        turnstile.verify(token, "auth_register");
        redis.consume(email, Purpose.REGISTER, code);
        String hash = passwords.encode(password);
        try {
            return tx.execute(status -> sessions.create(accounts.register(email, hash)));
        } catch (DuplicateKeyException e) {
            throw new BizException(
                    409, "EMAIL_ALREADY_REGISTERED", "This address is already registered");
        }
    }

    public SessionManager.Issued login(String email, String password, String token, String ip) {
        var attempt = redis.attempt(email, ip);
        if (attempt.auditEmailLimit()) accounts.auditLoginPressure(email);
        if (attempt.challenge()) turnstile.verify(token, "auth_login");
        var found = accounts.find(email);
        String hash = found.map(Account::passwordHash).orElse(dummyHash);
        if (!Credentials.strong(password) || !passwords.matches(password, hash) || found.isEmpty())
            throw invalid();
        var issued =
                tx.execute(
                        status -> {
                            // BCrypt runs before taking the user lock. Reject a concurrently
                            // changed password.
                            var current =
                                    accounts.lock(found.get().id()).orElseThrow(this::invalid);
                            if (!current.passwordHash().equals(hash)) throw invalid();
                            accounts.audit(current.id(), current.id(), "LOGIN");
                            return sessions.create(current);
                        });
        redis.success(attempt);
        return issued;
    }

    public void reset(String email, String password, String code, String token) {
        validate(password);
        turnstile.verify(token, "auth_password_reset");
        redis.consume(email, Purpose.RESET_PASSWORD, code);
        String hash = passwords.encode(password);
        accounts.find(email)
                .ifPresent(
                        account -> {
                            tx.executeWithoutResult(
                                    status -> {
                                        accounts.lock(account.id()).orElseThrow(this::invalid);
                                        accounts.reset(account.id(), hash);
                                        accounts.revokeAll(account.id());
                                    });
                            sessions.notifyRevocation(account.id(), null);
                        });
    }

    public void verify(SessionManager.ProfileVO user, String code) {
        redis.consume(user.email(), Purpose.VERIFY_EMAIL, code);
        tx.executeWithoutResult(status -> accounts.verify(user.id()));
    }

    public void disable(long actor, long userId) {
        if (actor == userId)
            throw new BizException(400, "VALIDATION_ERROR", "Cannot disable your own account");
        tx.executeWithoutResult(
                status -> {
                    accounts.lock(userId)
                            .orElseThrow(
                                    () -> new BizException(404, "NOT_FOUND", "Account not found"));
                    accounts.disable(actor, userId);
                    accounts.revokeAll(userId);
                });
        sessions.notifyRevocation(userId, null);
    }

    private void validate(String password) {
        if (!Credentials.strong(password))
            throw new BizException(
                    400,
                    "WEAK_PASSWORD",
                    "Use letters and digits, at least 8 characters and at most 72 UTF-8 bytes");
    }

    private BizException invalid() {
        return new BizException(401, "INVALID_CREDENTIALS", "Invalid email or password");
    }
}
