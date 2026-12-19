package com.largelunch.domain.recommendation;

import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import java.math.BigDecimal;
import java.util.*;

public record Turn(
        String conversationId,
        long expectedConversationVersion,
        String message,
        Budget budget,
        Map<String, String> filters,
        String task) {
    public record Budget(String amount, String currency, String scope) {
        public int cents() {
            if (!"AUD".equals(currency)
                    || !"MENU_SUBTOTAL".equals(scope)
                    || amount == null
                    || !amount.matches("[0-9]{1,7}(\\.[0-9]{1,2})?")) throw invalid();
            int cents = new BigDecimal(amount).movePointRight(2).intValueExact();
            if (cents <= 0) throw invalid();
            return cents;
        }
    }

    public Turn {
        if (conversationId == null
                || !conversationId.matches("[a-f0-9-]{36}")
                || expectedConversationVersion < 0
                || message == null
                || message.isBlank()
                || message.codePointCount(0, message.length()) > 2000
                || messageBytes(message) > 4000
                || budget == null) throw invalid();
        task = task == null ? "recommendation" : task;
        if (!Set.of("recommendation", "overview").contains(task)
                || ("overview".equals(task)
                        && (filters == null || !filters.containsKey("restaurantId"))))
            throw invalid();
        var query = new TreeMap<String, String>();
        if (filters != null) query.putAll(filters);
        if (query.containsValue(null)
                || query.containsKey("cursor")
                || query.containsKey("limit")
                || query.containsKey("maxPrice")
                || query.containsKey("portion")) throw invalid();
        query.put("maxPrice", BigDecimal.valueOf(budget.cents(), 2).toPlainString());
        query.put("portion", "SINGLE");
        filters = Collections.unmodifiableMap(query);
    }

    // Budget includes escaping inside the nested provider JSON, matching FastAPI.
    private static int messageBytes(String message) {
        int raw = message.getBytes(java.nio.charset.StandardCharsets.UTF_8).length;
        return raw
                + message.chars()
                        .map(
                                c ->
                                        switch (c) {
                                            case '"', '\\' -> 3;
                                            case '\n', '\r', '\t', '\b', '\f' -> 2;
                                            default -> c < 32 ? 6 : 0;
                                        })
                        .sum();
    }

    public Candidate select(List<Candidate> candidates, String id, int quantity) {
        Candidate chosen =
                candidates.stream()
                        .filter(c -> c.priceId().equals(id))
                        .findFirst()
                        .orElseThrow(Turn::invalidOutput);
        if (quantity != 1 || chosen.priceCents() <= 0 || chosen.priceCents() > budget.cents())
            throw invalidOutput();
        return chosen;
    }

    public static BizException invalid() {
        return new BizException(400, "VALIDATION_ERROR", "Invalid turn or AUD menu budget");
    }

    public static BizException invalidOutput() {
        return new BizException(502, "INVALID_MODEL_OUTPUT", "Invalid recommendation");
    }
}
