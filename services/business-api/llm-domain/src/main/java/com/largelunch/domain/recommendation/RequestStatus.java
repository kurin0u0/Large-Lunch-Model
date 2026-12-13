package com.largelunch.domain.recommendation;

import java.util.Map;

public record RequestStatus(
        String requestId,
        String state,
        Long conversationVersion,
        String errorCode,
        boolean reconciliationRequired,
        Map<String, Object> result) {}
