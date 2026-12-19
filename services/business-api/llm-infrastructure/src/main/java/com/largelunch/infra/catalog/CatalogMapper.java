package com.largelunch.infra.catalog;

import com.largelunch.domain.catalog.CatalogQuery;
import java.time.Instant;
import java.util.List;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

@Mapper
public interface CatalogMapper {
    record State(long revision, String releaseId) {}

    record Row(String document, String verified, long verificationRevision) {}

    record Selection(
            String releaseId,
            List<String> venues,
            CatalogQuery filter,
            String dishId,
            String priceId,
            Instant now) {}

    State active(@Param("external") boolean external);

    @Select(
            "SELECT profile FROM catalog_venue WHERE release_id=#{releaseId} ORDER BY restaurant_id")
    List<String> profiles(String releaseId);

    @Select(
            "SELECT EXISTS(SELECT 1 FROM catalog_offer WHERE release_id=#{releaseId} AND dish_id=#{dishId})")
    boolean dishExists(@Param("releaseId") String releaseId, @Param("dishId") String dishId);

    List<Row> offers(Selection selection);

    List<String> matchingVenues(Selection selection);

    boolean needsOptions(Selection selection);
}
