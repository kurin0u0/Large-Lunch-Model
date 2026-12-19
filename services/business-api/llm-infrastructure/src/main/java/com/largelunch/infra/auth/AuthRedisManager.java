package com.largelunch.infra.auth;

import static com.largelunch.infra.auth.AccessTokenManager.digest;

import com.largelunch.common.error.BizException;
import com.largelunch.domain.auth.Credentials.Purpose;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.time.Duration;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

@Component
public class AuthRedisManager {
    private static final Logger LOG = LoggerFactory.getLogger(AuthRedisManager.class);
    private static final DefaultRedisScript<Long> ISSUE = script("email_code_issue");
    private static final DefaultRedisScript<Long> REFUND = script("email_code_refund");
    private static final DefaultRedisScript<Long> VERIFY = script("email_code_verify");
    private static final DefaultRedisScript<Long> LOGIN = script("login_window");
    private final StringRedisTemplate redis;
    private final AuthSettings settings;
    private final String prefix;

    public AuthRedisManager(StringRedisTemplate redis, AuthSettings settings) {
        this.redis = redis;
        this.settings = settings;
        this.prefix = settings.prefix;
    }

    private static DefaultRedisScript<Long> script(String name) {
        var script = new DefaultRedisScript<Long>();
        script.setLocation(new ClassPathResource("lua/auth/" + name + ".lua"));
        script.setResultType(Long.class);
        return script;
    }

    private String hash(String key, String code) {
        // Bind the six digits to the address, purpose and server secret even if Redis is exposed.
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(
                    new SecretKeySpec(
                            settings.signingSecret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return HexFormat.of()
                    .formatHex(mac.doFinal((key + ":" + code).getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    public record Reservation(String cooldown, String daily, String codeKey, String id) {}

    public Reservation issue(String email, Purpose purpose, String ip, String code) {
        String scope = purpose + ":" + digest(email);
        String cooldown = prefix + "cooldown:" + scope;
        String daily = prefix + "daily:" + scope;
        String codeKey = prefix + "code:" + scope;
        String id = UUID.randomUUID().toString();
        var keys = List.of(cooldown, daily, codeKey, prefix + "send:" + digest(ip));
        long day = run(ISSUE, keys, hash(codeKey, code), id);
        if (day < 0) throw limited(-day);
        return new Reservation(cooldown, daily + ":" + day, codeKey, id);
    }

    public void refund(Reservation reservation) {
        run(
                REFUND,
                List.of(reservation.cooldown(), reservation.daily(), reservation.codeKey()),
                reservation.id());
    }

    public void consume(String email, Purpose purpose, String code) {
        String key = prefix + "code:" + purpose + ":" + digest(email);
        long result = run(VERIFY, List.of(key), hash(key, code));
        if (result == -1)
            throw new BizException(
                    400, "VERIFICATION_CODE_EXPIRED", "Request a new verification code");
        if (result != 1)
            throw new BizException(400, "INVALID_VERIFICATION_CODE", "Invalid verification code");
    }

    public record Attempt(
            String emailKey, String ipKey, String id, boolean challenge, boolean auditEmailLimit) {}

    public Attempt attempt(String email, String ip) {
        String emailKey = prefix + "login:email:" + digest(email);
        String ipKey = prefix + "login:ip:" + digest(ip);
        String id = UUID.randomUUID().toString();
        long decision = run(LOGIN, List.of(emailKey, ipKey), id);
        if (decision < 0) throw limited(-decision);
        return new Attempt(emailKey, ipKey, id, decision >= 1, decision == 2);
    }

    public void success(Attempt attempt) {
        try {
            redis.opsForZSet().remove(attempt.emailKey(), attempt.id());
            redis.opsForZSet().remove(attempt.ipKey(), attempt.id());
        } catch (DataAccessException e) {
            LOG.warn("Login window cleanup deferred to TTL");
        }
    }

    private long run(DefaultRedisScript<Long> script, List<String> keys, String... args) {
        try {
            Long result = redis.execute(script, keys, (Object[]) args);
            if (result != null) return result;
        } catch (DataAccessException e) {
            LOG.warn("Auth throttling store unavailable");
        }
        throw new BizException(
                503, "SERVICE_UNAVAILABLE", "Authentication temporarily unavailable");
    }

    private BizException limited(long seconds) {
        return new BizException(
                429, "AUTH_RATE_LIMITED", "Too many attempts, retry later", seconds);
    }

    public boolean revoked(AccessTokenManager.Identity token) {
        try {
            var values =
                    redis.opsForValue()
                            .multiGet(
                                    List.of(
                                            prefix + "revoked:sid:" + token.sessionId(),
                                            prefix + "user:min_iat:" + token.userId()));
            return values != null
                    && (values.get(0) != null
                            || (values.get(1) != null
                                    && token.issuedAt().getEpochSecond()
                                            < Long.parseLong(values.get(1))));
        } catch (DataAccessException | NumberFormatException e) {
            LOG.warn("Revocation cache unavailable, checking MySQL");
            return false; // Caller always verifies the authoritative MySQL session on a miss.
        }
    }

    public void revoke(long userId, String sessionId, Instant now) {
        String key = sessionId == null ? "user:min_iat:" + userId : "revoked:sid:" + sessionId;
        try {
            redis.opsForValue()
                    .set(
                            prefix + key,
                            Long.toString(now.getEpochSecond()),
                            Duration.ofSeconds(1860));
        } catch (DataAccessException e) {
            LOG.warn("Revocation persisted in MySQL but cache update unavailable");
        }
    }
}
