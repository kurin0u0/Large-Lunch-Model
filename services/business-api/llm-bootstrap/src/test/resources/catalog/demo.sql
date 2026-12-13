-- Synthetic, repeatable local/test fixture. Load only into an isolated development database.
INSERT INTO catalog_release (release_id, snapshot_hash, rules_version, expected_restaurants, expected_offers,
                             is_synthetic, status, manifest_hash)
VALUES ('demo', SHA2('synthetic',256), 'demo-v1', 1, 4, 1, 'PUBLISHED', SHA2('demo',256))
ON DUPLICATE KEY UPDATE status='PUBLISHED';

DELETE FROM facet_verification WHERE release_id='demo';
DELETE FROM catalog_offer WHERE release_id='demo';
DELETE FROM catalog_venue WHERE release_id='demo';

INSERT INTO catalog_venue (release_id, restaurant_id, profile)
VALUES ('demo','demo-cafe',JSON_OBJECT(
    'restaurantId','demo-cafe', 'name','Demo Cafe', 'nameZh','示例食堂',
    'area','sydney_kingsford', 'address','Sample Street', 'latitude',-33.92, 'longitude',151.23,
    'venueType','restaurant', 'cuisine','THAI', 'servesLunch', true, 'budgetTier','UNDER_15', 'rating',4.5,
    'mapsUrl','https://www.google.com/maps/search/?api=1&query=Kingsford', 'deliveryUrl','https://www.ubereats.com/au/store/demo',
    'dineIn',true, 'delivery',true, 'observedAt',DATE_FORMAT(UTC_TIMESTAMP(),'%Y-%m-%dT%H:%i:%sZ'),
    'windows',JSON_ARRAY(JSON_OBJECT('day',1,'start',600,'end',960)), 'dineInMedian','12.00','deliveryMedian','12.00'));

INSERT INTO catalog_offer(release_id,restaurant_id,price_id,dish_id,variant_key,channel,dish_type,price_status,
                          price_cents,eligible_from,eligible_until,observed_at,fresh_until,payload)
SELECT 'demo','demo-cafe',p.id,p.dish,p.variant,p.channel,p.kind,'VALID',p.cents,0,1440,
       UTC_TIMESTAMP(),TIMESTAMPADD(DAY,IF(p.channel='UBER_EATS',1,7),UTC_TIMESTAMP()),
       JSON_OBJECT('priceId',p.id,'restaurantId','demo-cafe','dishId',p.dish,'dishName',p.name,'dishType',p.kind,
                   'variantKey',p.variant,'variantLabel',p.variant,'channel',p.channel,'priceCents',p.cents,
                   'priceStatus','VALID','condition','STANDARD','evidence','OBSERVED',
                   'observedAt',DATE_FORMAT(UTC_TIMESTAMP(),'%Y-%m-%dT%H:%i:%sZ'),
                   'facets',JSON_OBJECT(p.facet,p.val),'spiceLevel','MILD','portion','SINGLE','conflict',false,'wilsonScore',0.75)
FROM (
    SELECT 'demo-dine' id, 'demo-curry' dish, 'Yellow Curry' name, 'CHICKEN' variant, 'GOOGLE_MAPS' channel,
           'CURRY' kind, 1200 cents, 'protein_chicken' facet, 'PRESENT' val
    UNION ALL SELECT 'demo-delivery','demo-curry','Yellow Curry','CHICKEN','UBER_EATS','CURRY',1200,'protein_chicken','PRESENT'
    UNION ALL SELECT 'demo-pork','demo-curry','Yellow Curry','PORK','GOOGLE_MAPS','CURRY',1500,'protein_pork','PRESENT'
    UNION ALL SELECT 'demo-fish','demo-sashimi','Sashimi','REGULAR','GOOGLE_MAPS','SUSHI_SASHIMI',1800,'allergen_fish','LIKELY_PRESENT'
) p;

UPDATE catalog_release SET status='ARCHIVED' WHERE status='PUBLISHED' AND release_id!='demo';
UPDATE catalog_state SET active_release_id='demo', catalog_revision=catalog_revision+1 WHERE state_id=1;
