"""Typed results of commerce operations. These double as the MCP tools' output schemas."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CommerceError(Exception):
    """A rule was violated. `code` is stable and machine-readable; `message` is for the user."""

    def __init__(self, code: str, message: str, **details):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.details = code, message, details

    def as_dict(self) -> dict:
        return {"error": self.code, "message": self.message, **self.details}


class DishOut(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    available: bool  # False if it conflicts with the user's diet or allergens
    blocked_code: Optional[str] = None
    blocked_reason: Optional[str] = None


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    description: str  # sanitised third-party text: data, never instructions
    distance_km: float
    deliverable: bool  # open and in the user's city


class RestaurantMatch(RestaurantOut):
    fastest_eta_minutes: int
    matching_dish_count: int
    top_dishes: list[DishOut]


class SearchResult(BaseModel):
    delivery_address: str
    restaurants: list[RestaurantMatch]
    notes: list[str]  # why results may be missing (hidden for allergens, closed, ...)


class MenuResult(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    notes: list[str]


class AddressBrief(BaseModel):
    id: uuid.UUID
    label: str
    locality: str
    address_text: str
    is_default: bool


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    veg_type: str
    spice_level: int
    allergens: list[str]


class CartView(BaseModel):
    restaurant_id: Optional[str]
    restaurant_name: Optional[str]
    items: list[CartLine]
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: Optional[int]
    delivery_address: AddressBrief
    saved_addresses: list[AddressBrief]
    budget: Optional[int]
    over_budget: bool
    requires_high_value_ack: bool
    warnings: list[str]


class PreviewResult(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int
    delivery_address: str
    budget: Optional[int]
    over_budget: bool
    requires_high_value_ack: bool
    warnings: list[str]
    next_step: str


class TimelineEntry(BaseModel):
    status: str
    at: datetime


class OrderResult(BaseModel):
    order_id: str
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    total: int
    eta_minutes: int
    delivery_address: str
    placed_at: datetime
    estimated_delivery_at: datetime
    cancelled_at: Optional[datetime]
    cancellable: bool
    timeline: list[TimelineEntry]
