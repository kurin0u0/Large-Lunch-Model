package com.largelunch.app.recommendation;

import com.fasterxml.jackson.databind.JsonNode;
import com.largelunch.app.auth.AccountRevoked;
import com.largelunch.app.auth.TurnstileService;
import com.largelunch.app.catalog.CatalogService;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.recommendation.*;
import com.largelunch.infra.recommendation.*;
import java.math.BigDecimal;
import java.util.*;
import java.util.function.Consumer;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

@Service
public class RecommendationService {
    private final ConversationRepository conversations;
    private final AdmissionLedger ledger;
    private final AiGateway gateway;
    private final TurnstileService challenges;
    private final CatalogService catalog;

    public RecommendationService(
            ConversationRepository conversations,
            AdmissionLedger ledger,
            AiGateway gateway,
            TurnstileService challenges,
            CatalogService catalog) {
        this.conversations = conversations;
        this.ledger = ledger;
        this.gateway = gateway;
        this.challenges = challenges;
        this.catalog = catalog;
    }

    public record Dispatch(
            Actor actor, String id, Turn turn, List<Candidate> candidates, boolean replay) {}

    public Dispatch prepare(Actor actor, String key, Turn turn, String challenge) {
        var ticket = ledger.begin(actor, key, turn, gateway.provider());
        if (ticket.replay()) return new Dispatch(actor, ticket.id(), turn, List.of(), true);
        try {
            challenges.verify(
                    challenge, "overview".equals(turn.task()) ? "ai_overview" : "ai_chat");
            var pool = catalog.recommendationPool(turn.filters(), gateway.external());
            ledger.admit(actor, ticket.id(), turn, gateway.provider(), pool);
            return new Dispatch(actor, ticket.id(), turn, pool.items(), false);
        } catch (RuntimeException failure) {
            ledger.close(actor.userId(), ticket.id(), errorCode(failure));
            throw failure;
        }
    }

    public RequestStatus execute(Dispatch job, Consumer<String> progress) {
        var user = job.actor().userId();
        if (!job.replay() && !job.candidates().isEmpty()) {
            try {
                var turn = job.turn();
                var choice =
                        gateway.call(
                                job.id(),
                                turn,
                                job.candidates(),
                                conversations.context(user, turn.conversationId()),
                                text -> {
                                    try {
                                        progress.accept(text);
                                    } catch (RuntimeException disconnected) {
                                        // Claim cancellation exactly once before generic stream
                                        // error handling.
                                        if (ledger.close(user, job.id(), "CANCELLED"))
                                            gateway.cancel(job.id());
                                        throw disconnected;
                                    }
                                });
                ledger.settle(job.id(), choice.input(), choice.output());
                var c = turn.select(job.candidates(), choice.id(), choice.quantity());
                Map<String, Object> result = new LinkedHashMap<>();
                result.put("priceId", c.priceId());
                result.put("dishId", c.dishId());
                result.put("variantKey", c.variantKey());
                result.put("restaurantId", c.restaurantId());
                result.put("restaurantName", c.restaurantName());
                result.put("dishName", c.dishName());
                result.put("mode", c.mode());
                result.put("channel", c.channel());
                result.put("catalogRevision", c.catalogRevision());
                result.put("quantity", 1);
                result.put("warnings", c.warnings());
                result.put("verificationRevision", c.verificationRevision());
                result.put(
                        "subtotal",
                        new Turn.Budget(
                                BigDecimal.valueOf(c.priceCents(), 2).toPlainString(),
                                "AUD",
                                "MENU_SUBTOTAL"));
                result.put("notice", "菜品小计，配送费与平台费用另计。过敏原信息请向门店核实。");
                result.put("reason", choice.reason());
                result.put("model", choice.model());
                result.put("truncated", choice.truncated());
                ledger.complete(
                        job.actor(),
                        job.id(),
                        c,
                        () -> catalog.revalidate(c, turn.filters(), gateway.external()),
                        result);
            } catch (RuntimeException failure) {
                ledger.close(user, job.id(), errorCode(failure));
            }
        }
        return status(user, job.id());
    }

    private String errorCode(RuntimeException failure) {
        return failure instanceof BizException ex ? ex.code() : "INTERNAL_ERROR";
    }

    public RequestStatus cancel(long user, String id) {
        var current = status(user, id);
        if (ledger.close(user, id, "CANCELLED")) {
            gateway.cancel(id);
            return status(user, id);
        }
        return current;
    }

    @EventListener
    public void revoked(AccountRevoked event) {
        for (String id :
                ledger.outstanding(event.userId(), Objects.toString(event.sessionId(), ""))) {
            if (ledger.close(event.userId(), id, "CANCELLED")) gateway.cancel(id);
        }
    }

    @Scheduled(fixedDelay = 30000, initialDelay = 30000)
    public void clean() {
        ledger.expire();
    }

    public RequestStatus status(long user, String id) {
        return conversations.status(user, id);
    }

    public JsonNode agents() {
        return gateway.agents();
    }

    public Map<String, Object> usage(long user) {
        return ledger.usage(user);
    }

    public void claim(String id) {
        ledger.claim(id);
    }

    public void settle(String id, int input, int output) {
        ledger.settle(id, input, output);
    }

    public Conversation create(long user, String title) {
        return conversations.create(user, title);
    }

    public List<Conversation> list(long user, String cursor, int limit) {
        return conversations.list(user, cursor, limit);
    }

    public Map<String, Object> detail(long user, String id, long before) {
        return Map.of(
                "conversation",
                conversations.find(user, id),
                "turns",
                conversations.history(user, id, before));
    }
}
