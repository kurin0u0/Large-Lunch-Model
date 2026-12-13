package com.largelunch.interfaces.catalog;

import static com.largelunch.domain.catalog.CatalogData.*;

import com.largelunch.app.catalog.CatalogService;
import com.largelunch.app.catalog.CatalogService.ItemVO;
import com.largelunch.app.catalog.CatalogService.Page;
import com.largelunch.app.catalog.CatalogService.RestaurantVO;
import com.largelunch.common.api.ApiResult;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class CatalogController {
    private final CatalogService service;

    public CatalogController(CatalogService service) {
        this.service = service;
    }

    @GetMapping("/taxonomy")
    public ApiResult<Map<String, List<String>>> taxonomy() {
        return ApiResult.ok(
                Map.of(
                        "areas",
                        List.of("sydney_kingsford", "sydney_kensington"),
                        "cuisines",
                        CUISINES,
                        "subCuisines",
                        SUB_CUISINES,
                        "dishTypes",
                        DISH_TYPES,
                        "allergens",
                        ALLERGENS,
                        "proteins",
                        PROTEINS,
                        "diet",
                        DIETS,
                        "spice",
                        SPICE,
                        "portion",
                        PORTIONS,
                        "venueTypes",
                        List.of("restaurant", "pub_bistro", "food_court", "fast_food")));
    }

    @GetMapping("/restaurants")
    public ApiResult<Page<RestaurantVO>> restaurants(@RequestParam Map<String, String> filters) {
        return ApiResult.ok(service.restaurants(filters));
    }

    @GetMapping("/restaurants/{id}")
    public ApiResult<RestaurantVO> restaurant(
            @PathVariable String id, @RequestParam Map<String, String> filters) {
        return ApiResult.ok(service.restaurant(id, filters));
    }

    @GetMapping("/restaurants/{id}/menu")
    public ApiResult<Page<ItemVO>> menu(
            @PathVariable String id, @RequestParam Map<String, String> filters) {
        var params = new HashMap<>(filters);
        params.put("restaurantId", id);
        return ApiResult.ok(service.items(params, null));
    }

    @GetMapping({"/menu-items", "/menu-items/search"})
    public ApiResult<Page<ItemVO>> items(@RequestParam Map<String, String> filters) {
        return ApiResult.ok(service.items(filters, null));
    }

    @GetMapping("/menu-items/{id}")
    public ApiResult<Page<ItemVO>> item(
            @PathVariable String id, @RequestParam Map<String, String> filters) {
        return ApiResult.ok(service.items(filters, id));
    }
}
