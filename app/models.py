"""Database schema. See ARCHITECTURE.md for the reasoning behind each table."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.constants import ALLERGENS, DIETS, VEG_TYPES


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


TS = DateTime(timezone=True)
ALLERGEN_ARRAY_CHECK = f"allergens <@ ARRAY[{', '.join(repr(a) for a in ALLERGENS)}]::varchar[]"


# ── Identity & profile ───────────────────────────────────────────────


class User(SQLModel, table=True):
    __tablename__ = "users"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    email: Optional[str] = Field(default=None, unique=True)  # NULL for eval-token users
    password_hash: Optional[str] = None  # bcrypt; NULL for eval-token users
    name: Optional[str] = None
    is_eval: bool = False
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class Profile(SQLModel, table=True):
    """1:1 with users. Always created in the same transaction as the user."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(_in("diet", DIETS), name="diet_valid"),
    )
    user_id: uuid.UUID = Field(foreign_key="users.id", primary_key=True, ondelete="CASCADE")
    diet: str
    # May include allergens the catalogue does not track (e.g. "sesame"); those are
    # reported to the user as unverifiable rather than dropped.
    allergens: list[str] = Field(default_factory=list, sa_column=Column(ARRAY(String), nullable=False))
    budget: Optional[int] = None  # default budget in ₹
    city: str
    updated_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class Address(SQLModel, table=True):
    """Created only through the authenticated REST API, never through MCP tools."""

    __tablename__ = "addresses"
    __table_args__ = (
        Index("one_default_address_per_user", "user_id", unique=True, postgresql_where=text("is_default")),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    label: str  # 'Home', 'Office'
    locality: str  # key into constants.LOCALITIES[city]
    address_text: str
    lat: float
    lng: float
    is_default: bool = False
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class AuthToken(SQLModel, table=True):
    __tablename__ = "auth_tokens"
    token_hash: bytes = Field(sa_column=Column(LargeBinary, primary_key=True))  # sha256(token)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)
    expires_at: Optional[datetime] = Field(default=None, sa_type=TS)  # NULL = no expiry
    revoked_at: Optional[datetime] = Field(default=None, sa_type=TS)


# ── Catalogue (seeded from the dataset, read-only at runtime) ────────


class Restaurant(SQLModel, table=True):
    __tablename__ = "restaurants"
    __table_args__ = (CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band_valid"),)
    id: str = Field(primary_key=True)  # 'R001', kept from the dataset
    name: str
    city: str = Field(index=True)
    cuisine: str
    description: str  # raw, as shipped (may contain prompt injections)
    description_safe: str  # instruction-like sentences removed; the only version tools return
    injection_flag: bool
    lat: float
    lng: float
    rating: float
    open_hours: str  # informational only
    is_open: bool  # authoritative for whether orders are accepted
    price_band: int


class Dish(SQLModel, table=True):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(_in("veg_type", VEG_TYPES), name="veg_type_valid"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_level_valid"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint(ALLERGEN_ARRAY_CHECK, name="allergens_valid"),
    )
    id: str = Field(primary_key=True)  # 'D0001'
    restaurant_id: str = Field(foreign_key="restaurants.id", index=True)
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(sa_column=Column(ARRAY(String), nullable=False))
    price: int  # whole rupees
    prep_minutes: int
    rating: float


# ── Cart ─────────────────────────────────────────────────────────────


class Cart(SQLModel, table=True):
    """One cart per user, holding items from one restaurant."""

    __tablename__ = "carts"
    user_id: uuid.UUID = Field(foreign_key="users.id", primary_key=True, ondelete="CASCADE")
    restaurant_id: Optional[str] = Field(default=None, foreign_key="restaurants.id")  # NULL when empty
    version: int = 0  # incremented on every mutation; binds previews to an exact cart state
    updated_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class CartItem(SQLModel, table=True):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity_valid"),)
    user_id: uuid.UUID = Field(foreign_key="carts.user_id", primary_key=True, ondelete="CASCADE")
    dish_id: str = Field(foreign_key="dishes.id", primary_key=True)
    quantity: int


# ── Confirmation flow & orders ───────────────────────────────────────


class OrderPreview(SQLModel, table=True):
    """Issued by preview_order. place_order succeeds only with a valid, unused, unexpired one."""

    __tablename__ = "order_previews"
    id: str = Field(primary_key=True)  # 'cnf_' + 128-bit random
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    cart_version: int
    restaurant_id: str = Field(foreign_key="restaurants.id")
    items: list[dict[str, Any]] = Field(sa_column=Column(JSONB, nullable=False))  # snapshot
    subtotal: int
    delivery_fee: int = 0
    total: int
    eta_minutes: int
    # Delivery address as confirmed (snapshot, so place_order takes no address argument).
    address_id: uuid.UUID
    address_label: str
    address_text: str
    lat: float
    lng: float
    requires_high_value_ack: bool
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)
    expires_at: datetime = Field(sa_type=TS)
    used_at: Optional[datetime] = Field(default=None, sa_type=TS)


class Order(SQLModel, table=True):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="idempotency_key_per_user"),
        Index("orders_user_placed", "user_id", "placed_at"),
    )
    id: str = Field(primary_key=True)  # 'ORD-' + random
    user_id: uuid.UUID = Field(foreign_key="users.id", ondelete="CASCADE")
    preview_id: str = Field(
        sa_column=Column(String, ForeignKey("order_previews.id"), unique=True, nullable=False)
    )  # unique: a preview can produce at most one order
    idempotency_key: Optional[str] = None
    restaurant_id: str = Field(foreign_key="restaurants.id")
    subtotal: int
    delivery_fee: int = 0
    total: int
    eta_minutes: int
    address_label: str
    address_text: str
    lat: float
    lng: float
    placed_at: datetime = Field(default_factory=utcnow, sa_type=TS)
    cancelled_at: Optional[datetime] = Field(default=None, sa_type=TS)


class OrderItem(SQLModel, table=True):
    __tablename__ = "order_items"
    order_id: str = Field(foreign_key="orders.id", primary_key=True, ondelete="CASCADE")
    dish_id: str = Field(foreign_key="dishes.id", primary_key=True)
    name: str  # snapshot
    unit_price: int  # snapshot
    quantity: int


# ── Group orders (bonus) ─────────────────────────────────────────────


class GroupOrder(SQLModel, table=True):
    """A host's cart opened to friends. Members' portions live in the host's cart_items (so preview and place
    work unchanged); group_items records who eats which portion, so each is checked against that person."""

    __tablename__ = "group_orders"
    __table_args__ = (CheckConstraint("status IN ('open', 'placed', 'closed')", name="group_status_valid"),)
    code: str = Field(primary_key=True)  # unguessable; whoever has it can join
    host_user_id: uuid.UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    restaurant_id: str = Field(foreign_key="restaurants.id")
    status: str = "open"
    order_id: Optional[str] = Field(default=None, foreign_key="orders.id")
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class GroupItem(SQLModel, table=True):
    __tablename__ = "group_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="group_quantity_valid"),)
    group_code: str = Field(foreign_key="group_orders.code", primary_key=True, ondelete="CASCADE")
    member_user_id: uuid.UUID = Field(foreign_key="users.id", primary_key=True, ondelete="CASCADE")
    dish_id: str = Field(foreign_key="dishes.id", primary_key=True)
    quantity: int


# ── Genie chat history ───────────────────────────────────────────────


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    title: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)


class Message(SQLModel, table=True):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'tool')", name="role_valid"),
        Index("messages_conversation_id", "conversation_id", "id"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: uuid.UUID = Field(foreign_key="conversations.id", ondelete="CASCADE")
    role: str
    content: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))  # OpenAI-format message
    created_at: datetime = Field(default_factory=utcnow, sa_type=TS)
