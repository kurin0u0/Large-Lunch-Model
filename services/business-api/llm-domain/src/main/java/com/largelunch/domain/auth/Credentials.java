package com.largelunch.domain.auth;

import java.nio.charset.StandardCharsets;
import java.util.Locale;

public final class Credentials {
    private Credentials() {}

    public enum Purpose {
        REGISTER,
        RESET_PASSWORD,
        VERIFY_EMAIL
    }

    public static String normalize(String email) {
        return email == null ? null : email.strip().toLowerCase(Locale.ROOT);
    }

    // BCrypt's limit applies to bytes, not Java UTF-16 chars.
    public static boolean strong(String password) {
        return password != null
                && password.codePointCount(0, password.length()) >= 8
                && password.getBytes(StandardCharsets.UTF_8).length <= 72
                && password.codePoints().anyMatch(Character::isLetter)
                && password.codePoints().anyMatch(Character::isDigit)
                && password.indexOf(0) == -1;
    }
}
