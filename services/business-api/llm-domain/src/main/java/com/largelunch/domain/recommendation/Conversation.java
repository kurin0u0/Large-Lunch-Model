package com.largelunch.domain.recommendation;

import java.time.Instant;

public record Conversation(
        String id, String title, long version, Instant createdAt, Instant expiresAt) {}
