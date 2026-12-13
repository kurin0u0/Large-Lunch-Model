package com.largelunch.infra.auth;

import com.largelunch.common.error.BizException;
import com.nimbusds.jose.*;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.crypto.MACVerifier;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.text.ParseException;
import java.time.Clock;
import java.time.Instant;
import java.util.Date;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Component;

@Component
public final class AccessTokenManager {
    private static final String ISSUER = "large-lunch-business-api";
    private final AuthSettings settings;
    private final Clock clock;

    public AccessTokenManager(AuthSettings settings, Clock clock) {
        this.settings = settings;
        this.clock = clock;
    }

    public record Identity(long userId, String sessionId, Instant issuedAt) {}

    public String issue(long userId, String sessionId, List<String> roles, Instant deadline) {
        Instant now = clock.instant();
        var claims =
                new JWTClaimsSet.Builder()
                        .issuer(ISSUER)
                        .subject(Long.toString(userId))
                        .claim("sid", sessionId)
                        .claim("token_use", "access")
                        .claim("roles", roles)
                        .jwtID(UUID.randomUUID().toString())
                        .issueTime(Date.from(now))
                        .expirationTime(Date.from(deadline))
                        .build();
        var jwt =
                new SignedJWT(
                        new JWSHeader.Builder(JWSAlgorithm.HS256)
                                .keyID(settings.kid)
                                .type(JOSEObjectType.JWT)
                                .build(),
                        claims);
        try {
            jwt.sign(new MACSigner(settings.signingSecret.getBytes(StandardCharsets.UTF_8)));
            return jwt.serialize();
        } catch (JOSEException e) {
            throw new IllegalStateException("JWT signing failed", e);
        }
    }

    public Identity verify(String raw) {
        try {
            SignedJWT token = SignedJWT.parse(raw);
            String kid = token.getHeader().getKeyID();
            String secret;
            if (settings.kid.equals(kid)) secret = settings.signingSecret;
            else if (!settings.previousSecret.isEmpty() && settings.previousKid.equals(kid))
                secret = settings.previousSecret;
            else throw invalid();
            if (!JWSAlgorithm.HS256.equals(token.getHeader().getAlgorithm())
                    || !token.verify(new MACVerifier(secret.getBytes(StandardCharsets.UTF_8))))
                throw invalid();
            var claims = token.getJWTClaimsSet();
            Instant now = clock.instant();
            if (!ISSUER.equals(claims.getIssuer())
                    || !"access".equals(claims.getStringClaim("token_use"))
                    || claims.getExpirationTime() == null
                    || !claims.getExpirationTime().toInstant().isAfter(now)
                    || claims.getIssueTime() == null
                    || claims.getIssueTime().toInstant().isAfter(now.plusSeconds(5))
                    || claims.getStringClaim("sid") == null
                    || claims.getJWTID() == null) throw invalid();
            return new Identity(
                    Long.parseLong(claims.getSubject()),
                    claims.getStringClaim("sid"),
                    claims.getIssueTime().toInstant());
        } catch (JOSEException | ParseException | IllegalArgumentException e) {
            throw invalid();
        }
    }

    public static String opaque() {
        return AuthSettings.randomToken();
    }

    public static String digest(String value) {
        try {
            return HexFormat.of()
                    .formatHex(
                            MessageDigest.getInstance("SHA-256")
                                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    static BizException invalid() {
        return new BizException(401, "AUTH_REQUIRED", "A valid access token is required");
    }
}
