package com.largelunch.app.catalog;

import static com.largelunch.domain.catalog.CatalogData.*;
import static com.largelunch.domain.catalog.CatalogQuery.invalid;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.error.BizException;
import com.largelunch.domain.catalog.Candidate;
import com.largelunch.domain.catalog.CatalogQuery;
import com.largelunch.domain.catalog.CatalogQuery.Cursor;
import com.largelunch.infra.catalog.CatalogMapper;
import com.largelunch.infra.catalog.CatalogMapper.Selection;
import com.largelunch.infra.catalog.VenueCacheManager;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class CatalogService {
    private final CatalogMapper mapper;
    private final VenueCacheManager cache;
    private final ObjectMapper json;
    private final Clock clock;
    private final java.time.Duration hoursMaxAge;

    public CatalogService(
            CatalogMapper mapper,
            VenueCacheManager cache,
            ObjectMapper json,
            Clock clock,
            @org.springframework.beans.factory.annotation.Value("${CATALOG_HOURS_MAX_AGE_DAYS:90}")
                    int hoursDays) {
        if (hoursDays < 1 || hoursDays > 365)
            throw new IllegalArgumentException("CATALOG_HOURS_MAX_AGE_DAYS must be 1..365");
        this.hoursMaxAge = java.time.Duration.ofDays(hoursDays);
        this.mapper = mapper;
        this.cache = cache;
        this.json = json;
        this.clock = clock;
    }

    public record Money(String amount, String currency) {}

    public record Fee(String type, Money amount, Instant observedAt) {}

    public record RestaurantVO(
            Venue profile,
            Integer distanceMeters,
            String openingStatus,
            Instant hoursObservedAt,
            List<Fee> excludedFees,
            String overviewStatus,
            long catalogRevision) {}

    public record ItemVO(
            String priceId,
            String dishId,
            String dishName,
            String nameZh,
            String nameEn,
            String dishType,
            String description,
            String restaurantId,
            String restaurantName,
            String variantKey,
            String variantLabel,
            String channel,
            String mode,
            Money price,
            String priceStatus,
            String priceCondition,
            String budgetScope,
            String freshness,
            Instant observedAt,
            String evidence,
            List<Fee> excludedFees,
            Map<String, String> facets,
            Set<String> verifiedAttributes,
            String spiceLevel,
            String portion,
            List<String> warnings,
            long catalogRevision) {}

    public record Page<T>(List<T> items, String cursor, String emptyReason) {}

    private record View(long revision, Map<String, RestaurantVO> restaurants, Selection selection) {
        boolean empty() {
            return restaurants.isEmpty();
        }
    }

    public Candidate.Pool recommendationPool(Map<String, String> filters, boolean external) {
        var eligible = candidates(filters, external);
        if (!eligible.isEmpty() || !"STRICT".equalsIgnoreCase(filters.get("allergenMode"))) {
            return new Candidate.Pool(eligible, false);
        }
        // Diagnose an empty set only. No unverified choice can enter the frozen pool.
        return new Candidate.Pool(List.of(), !candidates(ordinary(filters), external).isEmpty());
    }

    public List<Candidate> candidates(Map<String, String> filters, boolean external) {
        return candidates(filters, external, null);
    }

    private List<Candidate> candidates(
            Map<String, String> filters, boolean external, Candidate selected) {
        View view =
                view(
                        filters,
                        true,
                        false,
                        selected == null ? null : selected.dishId(),
                        external,
                        selected == null ? null : selected.priceId());
        if (view.empty()) return List.of();
        return mapper.offers(view.selection()).stream()
                .limit(30)
                .map(
                        row -> {
                            Offer offer = read(row.document(), Offer.class);
                            return new Candidate(
                                    view.revision(),
                                    offer.priceId(),
                                    offer.dishId(),
                                    offer.variantKey(),
                                    offer.restaurantId(),
                                    offer.dishName(),
                                    view.restaurants().get(offer.restaurantId()).profile().name(),
                                    offer.channel(),
                                    offer.mode(),
                                    offer.priceCents(),
                                    item(view, row, offer).warnings(),
                                    row.verificationRevision());
                        })
                .toList();
    }

    public boolean revalidate(Candidate candidate, Map<String, String> filters, boolean external) {
        // A different variant entering the top 30 must not invalidate a still eligible choice.
        return candidates(filters, external, candidate).contains(candidate);
    }

    public Page<RestaurantVO> restaurants(Map<String, String> filters) {
        View view = view(filters, false, true, null, false);
        CatalogQuery f = view.selection().filter();
        List<RestaurantVO> venues = new ArrayList<>(view.restaurants().values());
        if (!venues.isEmpty() && f.hasDishCondition()) {
            Set<String> matching = Set.copyOf(mapper.matchingVenues(view.selection()));
            venues.removeIf(t -> !matching.contains(t.profile().restaurantId()));
        }
        Comparator<RestaurantVO> sort =
                switch (f.sort()) {
                    case "price" ->
                            Comparator.comparing(
                                    r -> median(r.profile(), f.mode()),
                                    Comparator.nullsLast(Comparator.naturalOrder()));
                    case "rating" ->
                            Comparator.comparing(
                                    r -> r.profile().rating(),
                                    Comparator.nullsLast(Comparator.reverseOrder()));
                    case "distance" ->
                            Comparator.comparing(
                                    RestaurantVO::distanceMeters,
                                    Comparator.nullsLast(Comparator.naturalOrder()));
                    default ->
                            Comparator.comparing(
                                    r ->
                                            filters.containsKey("openAt")
                                                    ? rank(r.openingStatus())
                                                    : 0);
                };
        venues.sort(sort.thenComparing(r -> r.profile().restaurantId()));
        if (f.cursor() != null) {
            RestaurantVO last = view.restaurants().get(f.cursor().lastId());
            if (last == null) throw invalid();
            venues.removeIf(
                    row ->
                            sort.thenComparing(r -> r.profile().restaurantId()).compare(row, last)
                                    <= 0);
        }
        String cursor =
                venues.size() > f.limit()
                        ? new Cursor(
                                        view.revision(),
                                        venues.get(f.limit() - 1).profile().restaurantId(),
                                        0)
                                .encode()
                        : null;
        return new Page<>(
                venues.stream().limit(f.limit()).toList(),
                cursor,
                venues.isEmpty()
                        ? emptyReason(f, () -> !restaurants(ordinary(filters)).items().isEmpty())
                        : null);
    }

    public RestaurantVO restaurant(String id, Map<String, String> filters) {
        var scoped = new HashMap<>(filters);
        scoped.put("restaurantId", id);
        View view = view(scoped, false, true, null, false);
        RestaurantVO row = view.restaurants().get(id);
        if (row == null) throw notFound();
        return row;
    }

    public Page<ItemVO> menu(String restaurantId, Map<String, String> filters) {
        var scoped = new HashMap<>(filters);
        scoped.put("restaurantId", restaurantId);
        var page = items(scoped, null);
        // The path identifies a resource. A restrictive filter is not a missing restaurant.
        if (page.items().isEmpty()) restaurant(restaurantId, Map.of());
        return page;
    }

    public Page<ItemVO> items(Map<String, String> filters, String dishId) {
        View view = view(filters, false, false, dishId, false);
        CatalogQuery f = view.selection().filter();
        List<CatalogMapper.Row> rows = view.empty() ? List.of() : mapper.offers(view.selection());
        List<ItemVO> result =
                rows.stream()
                        .limit(f.limit())
                        .map(row -> item(view, row, read(row.document(), Offer.class)))
                        .toList();
        if (result.isEmpty()
                && dishId != null
                && (view.selection().releaseId() == null
                        || !mapper.dishExists(view.selection().releaseId(), dishId)))
            throw notFound();
        String cursor = null;
        if (rows.size() > f.limit()) {
            Offer last = read(rows.get(f.limit() - 1).document(), Offer.class);
            cursor =
                    new Cursor(
                                    view.revision(),
                                    last.priceId(),
                                    last.priceCents() == null
                                            ? Integer.MAX_VALUE
                                            : last.priceCents())
                            .encode();
        }
        String reason =
                result.isEmpty()
                        ? emptyReason(f, () -> !items(ordinary(filters), dishId).items().isEmpty())
                        : null;
        if (result.isEmpty()
                && !view.empty()
                && f.maxCents() != null
                && mapper.needsOptions(view.selection())) {
            reason = "REQUIRED_OPTIONS_UNKNOWN";
        }
        return new Page<>(result, cursor, reason);
    }

    private ItemVO item(View view, CatalogMapper.Row row, Offer offer) {
        CatalogQuery f = view.selection().filter();
        RestaurantVO restaurant = view.restaurants().get(offer.restaurantId());
        Map<String, String> verified = Map.of();
        try {
            if (row.verified() != null)
                verified = json.readValue(row.verified(), new TypeReference<>() {});
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Invalid verification", e);
        }
        Map<String, String> facets = new HashMap<>(offer.facets());
        Set<String> verifiedAttributes = new java.util.HashSet<>();
        // A human UNKNOWN never certifies a claim or suppresses an ingredient risk.
        verified.forEach(
                (key, value) -> {
                    if ("UNKNOWN".equals(value)) {
                        if ((key.startsWith("allergen_") || key.startsWith("protein_"))
                                && Set.of("PRESENT", "CONFIRMED_PRESENT", "LIKELY_PRESENT")
                                        .contains(facets.getOrDefault(key, "UNKNOWN"))) return;
                    } else {
                        verifiedAttributes.add(key);
                    }
                    facets.put(key, value);
                });
        List<String> warnings = new ArrayList<>();
        if (offer.conflict()) warnings.add("FACET_CONFLICT");
        if ("GUEST".equals(offer.condition())) warnings.add("GUEST_ENTRY_CONDITIONS");
        if ("ZERO_REQUIRES_OPTIONS".equals(offer.priceStatus()))
            warnings.add("REQUIRED_OPTIONS_UNKNOWN");
        if (!f.spices().isEmpty() && "UNKNOWN".equals(offer.spiceLevel()))
            warnings.add("SPICE_UNKNOWN");
        for (String allergen : f.allergens()) {
            if ("UNKNOWN".equals(facets.getOrDefault("allergen_" + allergen, "UNKNOWN")))
                warnings.add("ALLERGEN_UNKNOWN:" + allergen);
        }
        for (String protein : f.proteins()) {
            if ("UNKNOWN".equals(facets.getOrDefault("protein_" + protein, "UNKNOWN")))
                warnings.add("PROTEIN_UNKNOWN:" + protein);
        }
        return new ItemVO(
                offer.priceId(),
                offer.dishId(),
                offer.dishName(),
                offer.nameZh(),
                offer.nameEn(),
                offer.dishType(),
                offer.description(),
                offer.restaurantId(),
                restaurant.profile().name(),
                offer.variantKey(),
                offer.variantLabel(),
                offer.channel(),
                offer.mode(),
                offer.priceCents() == null
                        ? null
                        : new Money(
                                BigDecimal.valueOf(offer.priceCents(), 2).toPlainString(), "AUD"),
                offer.priceStatus(),
                offer.condition(),
                "MENU_SUBTOTAL",
                offer.freshness(view.selection().now()),
                offer.observedAt(),
                offer.evidence(),
                "DELIVERY".equals(offer.mode()) ? fees(restaurant.profile()) : List.of(),
                facets,
                verifiedAttributes,
                offer.spiceLevel(),
                offer.portion(),
                warnings,
                view.revision());
    }

    private View view(
            Map<String, String> filters,
            boolean recommendation,
            boolean restaurantList,
            String dishId,
            boolean external) {
        return view(filters, recommendation, restaurantList, dishId, external, null);
    }

    private View view(
            Map<String, String> filters,
            boolean recommendation,
            boolean restaurantList,
            String dishId,
            boolean external,
            String priceId) {
        Instant now = clock.instant();
        CatalogQuery f = CatalogQuery.parse(filters, recommendation, restaurantList, now);
        CatalogMapper.State active = mapper.active(external);
        Map<String, RestaurantVO> venues = new LinkedHashMap<>();
        if (f.cursor() != null && (active == null || f.cursor().revision() != active.revision())) {
            throw new BizException(409, "DATA_CHANGED", "Catalog changed. Restart pagination.");
        }
        if (active != null) {
            for (Venue v : cache.venues(active)) {
                if (!matches(v, f, restaurantList)) continue;
                Integer distance = distance(v, f, now);
                if (f.radiusMeters() != null && (distance == null || distance > f.radiusMeters()))
                    continue;
                String status = status(v, f);
                if (f.openOnly() && !"OPEN".equals(status)) continue;
                venues.put(
                        v.restaurantId(),
                        new RestaurantVO(
                                v,
                                distance,
                                status,
                                v.observedAt(),
                                "DINE_IN".equals(f.mode()) || !v.delivery() ? List.of() : fees(v),
                                "NOT_READY",
                                active.revision()));
            }
        }
        return new View(
                active == null ? 0 : active.revision(),
                venues,
                new Selection(
                        active == null ? null : active.releaseId(),
                        List.copyOf(venues.keySet()),
                        f,
                        dishId,
                        priceId,
                        now));
    }

    private boolean matches(Venue v, CatalogQuery f, boolean restaurants) {
        if (!v.supports(f.mode()) || f.excludeRestaurants().contains(v.restaurantId()))
            return false;
        if (f.restaurantId() != null && !v.restaurantId().equals(f.restaurantId())) return false;
        if (!f.area().isEmpty() && !f.area().contains(v.area())) return false;
        if (!f.cuisine().isEmpty() && !f.cuisine().contains(v.cuisine())) return false;
        if (!f.subCuisine().isEmpty()
                && (v.subCuisine() == null || !f.subCuisine().contains(v.subCuisine())))
            return false;
        if (!f.venueType().isEmpty() && !f.venueType().contains(v.venueType())) return false;
        if (!f.budgetTier().isEmpty() && !f.budgetTier().contains(v.budgetTier())) return false;
        if (f.servesLunch() != null && !f.servesLunch().equals(v.servesLunch())) return false;
        return !restaurants
                || f.q().isEmpty()
                || String.join(" ", v.name(), orEmpty(v.nameEn()), orEmpty(v.nameZh()))
                        .toLowerCase(Locale.ROOT)
                        .contains(f.q().toLowerCase(Locale.ROOT));
    }

    private static String orEmpty(String text) {
        return text == null ? "" : text;
    }

    private static int rank(String state) {
        return "OPEN".equals(state) ? 0 : "CLOSED".equals(state) ? 2 : 1;
    }

    private static BigDecimal median(Venue v, String mode) {
        String price = "DELIVERY".equals(mode) ? v.deliveryMedian() : v.dineInMedian();
        return price == null ? null : new BigDecimal(price);
    }

    private String status(Venue v, CatalogQuery f) {
        Instant at = f.openAt().toInstant();
        if (v.windows() == null
                || at.isBefore(v.observedAt())
                || !at.isBefore(v.observedAt().plus(hoursMaxAge))) return "HOURS_UNKNOWN";
        boolean open =
                v.windows().stream()
                        .anyMatch(
                                w ->
                                        f.openAt().getDayOfWeek().getValue() == w.day()
                                                && f.minute() >= w.start()
                                                && f.minute() < w.end());
        return open ? "OPEN" : "CLOSED";
    }

    private static Integer distance(Venue v, CatalogQuery f, Instant now) {
        if (f.lat() == null
                || v.latitude() == null
                || v.longitude() == null
                || now.isAfter(v.observedAt().plusSeconds(90 * 86400))) return null;
        double dLat = Math.toRadians(v.latitude() - f.lat()),
                dLon = Math.toRadians(v.longitude() - f.lng());
        double a =
                Math.pow(Math.sin(dLat / 2), 2)
                        + Math.cos(Math.toRadians(f.lat()))
                                * Math.cos(Math.toRadians(v.latitude()))
                                * Math.pow(Math.sin(dLon / 2), 2);
        return (int) Math.round(12742000 * Math.asin(Math.min(1, Math.sqrt(a))));
    }

    private static List<Fee> fees(Venue v) {
        return List.of(
                new Fee(
                        "DELIVERY_FEE",
                        v.deliveryFee() == null ? null : new Money(v.deliveryFee(), "AUD"),
                        v.feeObservedAt()),
                new Fee("SERVICE_FEE", null, null),
                new Fee("SMALL_ORDER_FEE", null, null));
    }

    private static Map<String, String> ordinary(Map<String, String> filters) {
        var ordinary = new HashMap<>(filters);
        ordinary.remove("allergenMode");
        return ordinary;
    }

    private static String emptyReason(
            CatalogQuery f, java.util.function.BooleanSupplier hasOrdinaryMatch) {
        return f.requiresVerification() && hasOrdinaryMatch.getAsBoolean()
                ? "STRICT_NO_VERIFIED_DATA"
                : "NO_MATCH";
    }

    private static BizException notFound() {
        return new BizException(404, "NOT_FOUND", "Catalog entry unavailable");
    }

    private <T> T read(String document, Class<T> type) {
        try {
            return json.readValue(document, type);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Invalid catalog offer", e);
        }
    }
}
