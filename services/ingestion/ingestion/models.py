from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_aud_price(raw: str | int | float | Decimal | None) -> Decimal | None:
    """Parse an AUD price string into a 2-decimal-place Decimal without binary float math."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw.quantize(Decimal("0.01")) if raw >= 0 else None
    text = str(raw).strip()
    if not text:
        return None
    # Match patterns like "$18.50", "A$18.50", "AUD 18.50", "18.50", "18"
    m = re.search(r"(?:A\$|AU\$|AUD|\$)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", text)
    if not m:
        return None
    num_str = m.group(1).replace(",", "")
    try:
        val = Decimal(num_str).quantize(Decimal("0.01"))
        return val if val >= Decimal("0.00") else None
    except InvalidOperation:
        return None


class ScrapedOption(BaseModel):
    option_id: str | None = None
    name: str
    price_delta: Decimal = Decimal("0.00")
    availability: str = "AVAILABLE"


class ScrapedOptionGroup(BaseModel):
    option_group_id: str | None = None
    name: str
    min_select: int = 0
    max_select: int = 1
    required: bool = False
    options: list[ScrapedOption] = Field(default_factory=list)


class ScrapedItemRating(BaseModel):
    rating_score: Decimal | None = None
    thumbs_up_pct: Decimal | None = None
    rating_count: int | None = None
    likes_count: int | None = None
    dislikes_count: int | None = None
    popularity_badge: str | None = None
    raw_rating_text: str | None = None


class ScrapedMenuItem(BaseModel):
    external_item_id: str | None = None
    name_original: str
    name_en: str | None = None
    category_name: str | None = None
    description: str | None = None
    variant_key: str = "REGULAR"
    variant_label: str | None = None
    base_price: Decimal | None = None
    currency: str = "AUD"
    tax_status: str = "INCLUSIVE"
    availability: str = "AVAILABLE"
    availability_evidence_type: str = "LISTED_ON_MENU"
    option_groups: list[ScrapedOptionGroup] = Field(default_factory=list)
    image_url: str | None = None
    dietary_tags: list[str] = Field(default_factory=list)
    rating: ScrapedItemRating | None = None

    @field_validator("base_price", mode="before")
    @classmethod
    def _coerce_price(cls, v: Any) -> Decimal | None:
        return parse_aud_price(v)


class ScrapedStoreRating(BaseModel):
    rating_score: Decimal | None = None
    rating_scale: Decimal = Decimal("5.00")
    rating_count: int | None = None
    rating_breakdown: dict[str, int] | None = None
    price_level: str | None = None
    delivery_fee_text: str | None = None
    delivery_time_text: str | None = None


class ScrapedReview(BaseModel):
    external_review_id: str | None = None
    author_name: str | None = None
    author_profile_url: str | None = None
    rating_score: Decimal | None = None
    review_text: str | None = None
    language: str | None = None
    published_at: datetime | None = None
    published_relative: str | None = None
    likes_count: int | None = None
    owner_reply_text: str | None = None
    owner_reply_at: datetime | None = None
    mentioned_dishes: list[str] = Field(default_factory=list)
    photo_urls: list[str] = Field(default_factory=list)


class ScrapedMenuImage(BaseModel):
    source_url: str
    image_category: str = "MENU"  # MENU, DISH, STOREFRONT
    caption: str | None = None
    local_rel_path: str | None = None
    object_key: str | None = None
    content_sha256: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    width_px: int | None = None
    height_px: int | None = None
    sort_order: int = 0


class ScrapedPlace(BaseModel):
    platform: str  # GOOGLE_MAPS, UBER_EATS, DOORDASH, HUNGRYPANDA
    fulfillment_type: str = "DINE_IN"  # DINE_IN or DELIVERY
    external_id: str
    external_url: str
    name_original: str
    name_en: str | None = None
    aliases: list[str] = Field(default_factory=list)
    address_full: str | None = None
    area_id: str = "sydney_kingsford"
    suburb: str = "Kingsford"
    state: str = "NSW"
    postcode: str = "2032"
    country: str = "Australia"
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    primary_category: str | None = None
    categories: list[str] = Field(default_factory=list)
    venue_type: str = "restaurant"
    cuisine_tags: list[str] = Field(default_factory=list)
    phone: str | None = None
    website_url: str | None = None
    opening_hours: dict[str, Any] | list[str] | None = None
    dine_in_status: str = "UNKNOWN"
    delivery_status: str = "UNKNOWN"
    pickup_status: str = "UNKNOWN"
    price_level: str | None = None
    business_status: str = "OPERATIONAL"
    store_rating: ScrapedStoreRating | None = None
    delivery_fee: Decimal | None = None
    service_fee: Decimal | None = None
    menu_items: list[ScrapedMenuItem] = Field(default_factory=list)
    menu_images: list[ScrapedMenuImage] = Field(default_factory=list)
    reviews: list[ScrapedReview] = Field(default_factory=list)
    delivery_links: dict[str, str] = Field(default_factory=dict)
    matched_branch_id: str | None = None
    match_confidence: Decimal | None = None
    match_review_status: str | None = None
    match_evidence: dict[str, Any] | None = None
    observed_at: datetime = Field(default_factory=utc_now)
    parser_version: str = "v1"
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
