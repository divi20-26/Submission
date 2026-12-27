import os
import sqlite3
import secrets
import math
import json
import time
import hashlib
import hmac
import re
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Any, Literal, Annotated
from collections.abc import AsyncIterator
from typing_extensions import TypedDict, Required

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "1797832421911-twiggy_genie_v1" / "twiggy_genie_v1"
DB_PATH = Path(os.getenv("DATABASE_PATH", str(ROOT / "twiggy.db")))

mcp_authorization: ContextVar[Optional[str]] = ContextVar("mcp_authorization", default=None)
mcp_server = MCPServer(
    "Twiggy Genie",
    version="1.0.0",
    instructions=(
        "Use catalogue tools for real restaurant and dish data. "
        "Call preview_order before placing an order, and only call place_order "
        "after the user explicitly approves that preview."
    ),
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie API", version="1.0.0", lifespan=lifespan)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def authenticate_mcp_requests(request, call_next):
    if request.url.path == "/mcp" or request.url.path.startswith("/mcp/"):
        if request.method == "OPTIONS":
            return await call_next(request)
        authorization = request.headers.get("authorization")
        try:
            resolve_user(authorization)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        token = mcp_authorization.set(authorization)
        try:
            return await call_next(request)
        finally:
            mcp_authorization.reset(token)
    return await call_next(request)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def rowdict(row: sqlite3.Row | None):
    return dict(row) if row is not None else None


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    con = connect()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT,
            name TEXT, diet TEXT DEFAULT 'any', city TEXT,
            allergens TEXT DEFAULT '[]', budget REAL,
            lat REAL, lng REAL, address TEXT
        );
        CREATE TABLE IF NOT EXISTS restaurants (
            id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT,
            description TEXT, lat REAL, lng REAL, rating REAL,
            open_hours TEXT, is_open INTEGER, price_band INTEGER
        );
        CREATE TABLE IF NOT EXISTS dishes (
            id TEXT PRIMARY KEY, restaurant_id TEXT, name TEXT, veg_type TEXT,
            jain_friendly INTEGER, spice_level INTEGER, allergens TEXT,
            price REAL, prep_minutes INTEGER, rating REAL,
            FOREIGN KEY(restaurant_id) REFERENCES restaurants(id)
        );
        CREATE TABLE IF NOT EXISTS carts (
            id TEXT PRIMARY KEY, user_id TEXT UNIQUE,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, cart_id TEXT,
            dish_id TEXT, quantity INTEGER,
            UNIQUE(cart_id, dish_id),
            FOREIGN KEY(cart_id) REFERENCES carts(id),
            FOREIGN KEY(dish_id) REFERENCES dishes(id)
        );
        CREATE TABLE IF NOT EXISTS confirmations (
            id TEXT PRIMARY KEY, user_id TEXT, cart_hash TEXT,
            total REAL, expires_at TEXT, consumed INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY, user_id TEXT, restaurant_id TEXT,
            status TEXT, total REAL, confirmation_id TEXT,
            address TEXT, created_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT,
            dish_id TEXT, quantity INTEGER, price REAL,
            FOREIGN KEY(order_id) REFERENCES orders(id)
        );
        CREATE TABLE IF NOT EXISTS tokens (
            token TEXT PRIMARY KEY, user_id TEXT, expires_at TEXT
        );
        """
    )
    con.commit()
    if con.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 0:
        restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
        con.executemany(
            "INSERT INTO restaurants VALUES (:id,:name,:city,:cuisine,:description,:lat,:lng,:rating,:open_hours,:is_open,:price_band)",
            [
                {
                    **r,
                    "is_open": int(r["is_open"]),
                }
                for r in restaurants
            ],
        )
        con.executemany(
            "INSERT INTO dishes VALUES (:id,:restaurant_id,:name,:veg_type,:jain_friendly,:spice_level,:allergens,:price,:prep_minutes,:rating)",
            [
                {
                    **d,
                    "jain_friendly": int(d["jain_friendly"]),
                    "allergens": json.dumps(d["allergens"]),
                }
                for d in dishes
            ],
        )
        con.commit()
    con.close()


init_db()


class RegisterModel(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    name: Optional[str] = None
    diet: Optional[Literal["any", "veg", "vegetarian", "nonveg", "jain"]] = "any"
    allergens: list[str] = Field(default_factory=list)
    city: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    budget: Optional[float] = Field(default=None, ge=0)


class LoginModel(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(max_length=128)


class CartItemModel(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=100)


class QuantityUpdateModel(BaseModel):
    quantity: int = Field(ge=1, le=100)


class PlaceOrderModel(BaseModel):
    confirmation_id: str = Field(min_length=1)


class ProfileUpdateModel(BaseModel):
    name: Optional[str] = None
    diet: Optional[Literal["any", "veg", "vegetarian", "nonveg", "jain"]] = None
    allergens: Optional[list[str]] = None
    city: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    budget: Optional[float] = Field(default=None, ge=0)


def bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    return parts[1]


def resolve_user(authorization: Optional[str]) -> dict:
    token = bearer_token(authorization)
    con = connect()
    row = con.execute(
        "SELECT u.* FROM tokens t JOIN users u ON u.id=t.user_id "
        "WHERE t.token=? AND t.expires_at>?",
        (token, utcnow().isoformat()),
    ).fetchone()
    con.close()
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid or expired bearer token")
    return rowdict(row)


def public_user(user: dict):
    result = dict(user)
    result.pop("password", None)
    return result


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):
        try:
            _, n, r, p, salt_hex, digest_hex = stored.split("$")
            digest = hashlib.scrypt(
                password.encode(),
                salt=bytes.fromhex(salt_hex),
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=len(bytes.fromhex(digest_hex)),
            )
            return hmac.compare_digest(digest.hex(), digest_hex)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(
        stored,
        hashlib.sha256(password.encode()).hexdigest()
        if len(stored) == 64
        else password,
    )


def get_cart(user_id: str):
    con = connect()
    row = con.execute("SELECT * FROM carts WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        cid = "CART-" + secrets.token_hex(6)
        con.execute("INSERT INTO carts(id,user_id) VALUES(?,?)", (cid, user_id))
        con.commit()
    con.close()


def haversine(lat1, lng1, lat2, lng2):
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return 10.0
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def serialize_dish(row: sqlite3.Row, user_lat=None, user_lng=None):
    d = dict(row)
    d["allergens"] = json.loads(d["allergens"] or "[]")
    d["jain_friendly"] = bool(d["jain_friendly"])
    d["delivery_eta_minutes"] = d["prep_minutes"] + (
        12 if user_lat is None or user_lng is None else max(5, int(haversine(user_lat, user_lng,
            d["lat"], d["lng"]) / 20 * 60)) if "lat" in d.keys() else 12
    )
    d.pop("lat", None)
    d.pop("lng", None)
    return d


@app.get("/")
def root():
    return {"name": "Twiggy Genie", "status": "ok", "mcp": "/mcp", "eval_token": "/api/eval/token"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/eval/token")
@app.post("/api/eval/token")
def eval_token():
    token = secrets.token_urlsafe(32)
    user_id = "USR-EVAL-" + secrets.token_hex(8).upper()
    expires_at = utcnow() + timedelta(days=1)
    con = connect()
    con.execute(
        "INSERT INTO users(id,email,password,name,diet,city,allergens) VALUES(?,?,?,?,?,?,?)",
        (user_id, f"{user_id.lower()}@twiggy.invalid", None, "Evaluation User",
         "any", "Bengaluru", "[]"),
    )
    con.execute("INSERT INTO carts(id,user_id) VALUES(?,?)",
                ("CART-" + secrets.token_hex(6), user_id))
    con.execute(
        "INSERT INTO tokens(token,user_id,expires_at) VALUES(?,?,?)",
        (token, user_id, expires_at.isoformat()),
    )
    con.commit()
    con.close()
    return {"token": token, "bearer_token": token, "expires_in": 86400}


@app.post("/api/auth/register")
def register(data: RegisterModel):
    uid = "USR-" + secrets.token_hex(6)
    con = connect()
    try:
        con.execute(
            "INSERT INTO users(id,email,password,name,diet,city,allergens,lat,lng,address,budget) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (uid, data.email.lower(), hash_password(data.password),
             data.name or data.email.split("@")[0], data.diet, data.city,
             json.dumps(data.allergens), data.lat, data.lng, data.address, data.budget),
        )
        con.execute("INSERT INTO carts(id,user_id) VALUES(?,?)",
                    ("CART-" + secrets.token_hex(6), uid))
        con.commit()
    except sqlite3.IntegrityError:
        con.close()
        raise HTTPException(status_code=409, detail="Email already registered")
    token = "TK-" + secrets.token_hex(24)
    con.execute("INSERT INTO tokens(token,user_id,expires_at) VALUES(?,?,?)",
                (token, uid, (utcnow() + timedelta(days=1)).isoformat()))
    con.commit()
    row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    con.close()
    return {"token": token, "user": public_user(rowdict(row))}


@app.post("/api/auth/login")
def login(data: LoginModel):
    con = connect()
    row = con.execute("SELECT * FROM users WHERE email=?", (data.email.lower(),)).fetchone()
    if row is None:
        con.close()
        raise HTTPException(status_code=401, detail="Invalid credentials")
    stored = row["password"] or ""
    password_ok = verify_password(data.password, stored)
    con.close()
    if not password_ok:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = "TK-" + secrets.token_hex(24)
    con = connect()
    con.execute("INSERT INTO tokens(token,user_id,expires_at) VALUES(?,?,?)",
                (token, row["id"], (utcnow() + timedelta(days=1)).isoformat()))
    con.commit()
    con.close()
    return {"token": token, "user": public_user(rowdict(row))}


@app.get("/api/users/me")
def me(authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    user["allergens"] = json.loads(user["allergens"] or "[]")
    return public_user(user)


@app.get("/api/restaurants")
def search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[str] = None,
    is_open: Optional[bool] = None,
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    limit: int = Query(default=50, ge=1, le=120),
):
    con = connect()
    clauses = []
    params = []
    if city:
        clauses.append("LOWER(city)=LOWER(?)")
        params.append(city)
    if cuisine:
        clauses.append("LOWER(cuisine)=LOWER(?)")
        params.append(cuisine)
    if is_open is not None:
        clauses.append("is_open=?")
        params.append(int(is_open))
    if min_rating is not None:
        clauses.append("rating>=?")
        params.append(min_rating)
    if max_price_band is not None:
        clauses.append("price_band<=?")
        params.append(max_price_band)
    sql = "SELECT * FROM restaurants"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY rating DESC LIMIT ?"
    params.append(limit)
    rows = con.execute(sql, params).fetchall()
    con.close()
    return [rowdict(r) for r in rows]


@app.get("/api/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str):
    con = connect()
    row = con.execute("SELECT * FROM restaurants WHERE id=?", (restaurant_id.upper(),)).fetchone()
    con.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return rowdict(row)


@app.get("/api/restaurants/{restaurant_id}/menu")
@app.get("/api/menu/{restaurant_id}")
def get_menu(
    restaurant_id: str,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    allergen_free: Optional[str] = None,
    max_price: Optional[float] = None,
    max_eta: Optional[int] = None,
    limit: int = Query(default=100, ge=1, le=100),
):
    con = connect()
    restaurant = con.execute(
        "SELECT * FROM restaurants WHERE id=?", (restaurant_id.upper(),)
    ).fetchone()
    if restaurant is None:
        con.close()
        raise HTTPException(status_code=404, detail="Restaurant not found")
    clauses = ["d.restaurant_id=?"]
    params: list[Any] = [restaurant_id.upper()]
    if veg_only:
        clauses.append("d.veg_type='veg'")
    if jain_only:
        clauses.append("d.jain_friendly=1")
    if max_price is not None:
        clauses.append("d.price<=?")
        params.append(max_price)
    sql = "SELECT d.*, r.lat, r.lng FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE " + " AND ".join(clauses)
    sql += " ORDER BY d.rating DESC LIMIT ?"
    params.append(limit)
    rows = con.execute(sql, params).fetchall()
    con.close()
    forbidden = {x.strip().lower() for x in (allergen_free or "").split(",") if x.strip()}
    result = []
    for row in rows:
        dish = serialize_dish(row)
        if forbidden.intersection({x.lower() for x in dish["allergens"]}):
            continue
        if max_eta is not None and dish["delivery_eta_minutes"] > max_eta:
            continue
        result.append(dish)
    return {"restaurant": rowdict(restaurant), "dishes": result}


def parse_food_intent(text: str, cities: list[str], cuisines: list[str]) -> dict:
    lowered = text.casefold()
    city = next(
        (value for value in sorted(cities, key=len, reverse=True)
         if re.search(rf"\b{re.escape(value.casefold())}\b", lowered)),
        None,
    )
    cuisine = next(
        (value for value in sorted(cuisines, key=len, reverse=True)
         if re.search(rf"\b{re.escape(value.casefold())}\b", lowered)),
        None,
    )
    budget_match = re.search(
        r"\b(?:under|below|less than|max(?:imum)?)\s*(?:₹|rs\.?\s*)?(\d{2,6})\b",
        lowered,
    )
    allergens = set()
    allergen_patterns = {
        "peanut": r"(?:peanuts?|groundnuts?|nuts?)",
        "tree_nut": r"(?:tree\s+nuts?|cashews?|almonds?|walnuts?)",
        "dairy": r"(?:dairy|milk)",
        "shellfish": r"(?:shellfish|prawns?|shrimp)",
        "gluten": r"gluten",
        "soy": r"soya?",
        "egg": r"eggs?",
    }
    for allergen, terms in allergen_patterns.items():
        if re.search(
            rf"\b(?:no|without|allergic to|allergy to|avoid)\s+(?:any\s+)?{terms}\b",
            lowered,
        ):
            allergens.add(allergen)
    if re.search(r"\b(?:no|without|allergic to|allergy to|avoid)\s+(?:any\s+)?nuts?\b", lowered):
        allergens.update(("peanut", "tree_nut"))
    diet = None
    if re.search(r"\bjain\b", lowered):
        diet = "jain"
    elif re.search(r"\b(?:vegetarian|veg)\b", lowered) and not re.search(r"\bnon[\s-]?veg\b", lowered):
        diet = "veg"
    elif re.search(r"\bnon[\s-]?veg\b", lowered):
        diet = "nonveg"
    min_spice = 4 if re.search(r"\bspicy\b|\bspicey\b", lowered) else None
    max_spice = 2 if re.search(r"\bmild\b|\blow spice\b", lowered) else None
    sort_by_price = bool(re.search(r"\bcheapest|cheaper|lowest price|low cost\b", lowered))

    remainder = lowered
    for value in [city, cuisine]:
        if value:
            remainder = re.sub(rf"\b{re.escape(value.casefold())}\b", " ", remainder)
    if budget_match:
        remainder = remainder.replace(budget_match.group(0), " ")
    for pattern in (
        r"\b(?:no|without|allergic to|allergy to|avoid)\b",
        r"\b(?:peanuts?|groundnuts?|nuts?|tree|cashews?|almonds?|walnuts?|dairy|milk|"
        r"shellfish|prawns?|shrimp|gluten|soya?|eggs?)\b",
    ):
        remainder = re.sub(pattern, " ", remainder)
    stop_words = {
        "a", "an", "and", "at", "best", "cheapest", "cheaper", "dishes", "dish",
        "find", "food", "for", "get", "healthy", "in", "less", "me", "of", "please",
        "show", "something", "the", "under", "want", "with", "lowest", "price", "cost",
        "spicy", "spicey", "mild", "low", "high", "than", "max", "maximum", "rs",
        "vegetarian", "veg", "nonveg", "jain", "₹",
    }
    keywords = [
        word for word in re.findall(r"[a-z0-9]+", remainder)
        if word not in stop_words and not word.isdigit()
    ]
    return {
        "city": city,
        "cuisine": cuisine,
        "diet": diet,
        "allergens": sorted(allergens),
        "max_price": float(budget_match.group(1)) if budget_match else None,
        "min_spice": min_spice,
        "max_spice": max_spice,
        "sort_by_price": sort_by_price,
        "keywords": keywords,
    }


@app.get("/api/search/dishes")
def search_dishes(
    q: str = Query(default="", max_length=200),
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    limit: int = Query(default=18, ge=1, le=50),
    authorization: Optional[str] = Header(default=None),
):
    user = resolve_user(authorization)
    con = connect()
    cities = [row["city"] for row in con.execute(
        "SELECT DISTINCT city FROM restaurants ORDER BY city"
    ).fetchall()]
    cuisines = [row["cuisine"] for row in con.execute(
        "SELECT DISTINCT cuisine FROM restaurants ORDER BY cuisine"
    ).fetchall()]
    intent = parse_food_intent(q, cities, cuisines)
    resolved_city = city or intent["city"] or user.get("city")
    resolved_cuisine = cuisine or intent["cuisine"]
    diet = (user.get("diet") or "any").lower()
    if intent["diet"]:
        diet = intent["diet"]
    allergens = {
        value.casefold()
        for value in json.loads(user.get("allergens") or "[]")
    }
    allergens.update(intent["allergens"])
    price_caps = [value for value in (user.get("budget"), intent["max_price"]) if value is not None]
    max_price = min(float(value) for value in price_caps) if price_caps else None

    clauses = ["r.is_open=1"]
    params: list[Any] = []
    if resolved_city:
        clauses.append("LOWER(r.city)=LOWER(?)")
        params.append(resolved_city)
    if resolved_cuisine:
        clauses.append("LOWER(r.cuisine)=LOWER(?)")
        params.append(resolved_cuisine)
    for keyword in intent["keywords"]:
        clauses.append("LOWER(d.name) LIKE ?")
        params.append(f"%{keyword}%")
    if diet in {"veg", "vegetarian"}:
        clauses.append("d.veg_type='veg'")
    elif diet == "jain":
        clauses.extend(("d.veg_type='veg'", "d.jain_friendly=1"))
    elif diet == "nonveg":
        clauses.append("d.veg_type IN ('egg','nonveg')")
    if max_price is not None:
        clauses.append("d.price<=?")
        params.append(max_price)
    if intent["min_spice"] is not None:
        clauses.append("d.spice_level>=?")
        params.append(intent["min_spice"])
    if intent["max_spice"] is not None:
        clauses.append("d.spice_level<=?")
        params.append(intent["max_spice"])
    sql = (
        "SELECT d.*,r.lat,r.lng,r.name AS restaurant_name,r.city AS restaurant_city,"
        "r.cuisine AS restaurant_cuisine,r.rating AS restaurant_rating "
        "FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE "
        + " AND ".join(clauses)
    )
    rows = con.execute(sql, params).fetchall()
    con.close()

    results = []
    for row in rows:
        dish = serialize_dish(row, user.get("lat"), user.get("lng"))
        dish_allergens = {value.casefold() for value in dish["allergens"]}
        if allergens.intersection(dish_allergens):
            continue
        restaurant = {
            "id": dish["restaurant_id"],
            "name": dish.pop("restaurant_name"),
            "city": dish.pop("restaurant_city"),
            "cuisine": dish.pop("restaurant_cuisine"),
            "rating": dish.pop("restaurant_rating"),
        }
        dish.pop("lat", None)
        dish.pop("lng", None)
        dish["restaurant"] = restaurant
        results.append(dish)
    if intent["sort_by_price"]:
        results.sort(key=lambda item: (item["price"], -item["rating"]))
    else:
        results.sort(key=lambda item: (-item["rating"], item["price"]))
    return {
        "results": results[:limit],
        "total_results": len(results),
        "filters": {
            "keywords": intent["keywords"],
            "city": resolved_city,
            "cuisine": resolved_cuisine,
            "diet": diet,
            "allergens_excluded": sorted(allergens),
            "max_price": max_price,
            "min_spice": intent["min_spice"],
            "sort": "price" if intent["sort_by_price"] else "rating",
        },
    }


def cart_snapshot(user_id: str):
    con = connect()
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user_id,)).fetchone()
    if cart is None:
        cid = "CART-" + secrets.token_hex(6)
        con.execute("INSERT INTO carts(id,user_id) VALUES(?,?)", (cid, user_id))
        con.commit()
        cart = con.execute("SELECT * FROM carts WHERE id=?", (cid,)).fetchone()
    rows = con.execute(
        "SELECT ci.quantity,d.*,r.name AS restaurant_name FROM cart_items ci "
        "JOIN dishes d ON d.id=ci.dish_id JOIN restaurants r ON r.id=d.restaurant_id "
        "WHERE ci.cart_id=? ORDER BY ci.id",
        (cart["id"],),
    ).fetchall()
    items = []
    total = 0.0
    for row in rows:
        price = float(row["price"])
        qty = int(row["quantity"])
        allergens = json.loads(row["allergens"] or "[]")
        items.append({
            "dish_id": row["id"],
            "name": row["name"],
            "restaurant_id": row["restaurant_id"],
            "restaurant_name": row["restaurant_name"],
            "quantity": qty,
            "price": price,
            "allergens": allergens,
            "veg_type": row["veg_type"],
            "jain_friendly": bool(row["jain_friendly"]),
            "line_total": round(price * qty, 2),
        })
        total += price * qty
    con.close()
    return {"cart_id": cart["id"], "items": items, "total": round(total, 2)}


def confirmation_hash(snapshot: dict, user: dict) -> str:
    constraints = {
        "diet": user.get("diet"),
        "allergens": sorted(json.loads(user.get("allergens") or "[]")),
        "budget": user.get("budget"),
        "address": user.get("address"),
        "lat": user.get("lat"),
        "lng": user.get("lng"),
    }
    payload = json.dumps(
        {"cart": snapshot, "constraints": constraints},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


@app.get("/api/cart")
def view_cart(authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    return cart_snapshot(user["id"])


@app.post("/api/cart/items")
def add_cart_item(data: CartItemModel, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    if data.quantity < 1 or data.quantity > 100:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 100")
    con = connect()
    dish = con.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?",
                       (data.dish_id.upper(),)).fetchone()
    if dish is None:
        con.close()
        raise HTTPException(status_code=404, detail="Dish not found")
    if not dish["is_open"]:
        con.close()
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    allergens = {value.lower() for value in json.loads(dish["allergens"] or "[]")}
    user_allergens = {value.lower() for value in json.loads(user["allergens"] or "[]")}
    if allergens.intersection(user_allergens):
        con.close()
        raise HTTPException(status_code=422, detail="Dish contains a user allergen")
    diet = (user["diet"] or "any").lower()
    if diet in {"veg", "vegetarian"} and dish["veg_type"] != "veg":
        con.close()
        raise HTTPException(status_code=422, detail="Dish violates vegetarian constraint")
    if diet == "jain" and not dish["jain_friendly"]:
        con.close()
        raise HTTPException(status_code=422, detail="Dish violates Jain constraint")
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    if cart is None:
        cart_id = "CART-" + secrets.token_hex(6)
        con.execute("INSERT INTO carts(id,user_id) VALUES(?,?)", (cart_id, user["id"]))
    else:
        cart_id = cart["id"]
    existing_restaurant = con.execute(
        "SELECT d.restaurant_id FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id "
        "WHERE ci.cart_id=? LIMIT 1", (cart_id,)
    ).fetchone()
    if existing_restaurant and existing_restaurant["restaurant_id"] != dish["restaurant_id"]:
        con.close()
        raise HTTPException(status_code=409, detail="Cart must contain dishes from one restaurant")
    current_total = con.execute(
        "SELECT COALESCE(SUM(ci.quantity*d.price),0) FROM cart_items ci "
        "JOIN dishes d ON d.id=ci.dish_id WHERE ci.cart_id=?",
        (cart_id,),
    ).fetchone()[0]
    budget = user.get("budget")
    if budget is not None and float(current_total) + float(dish["price"]) * data.quantity > float(budget):
        con.close()
        raise HTTPException(status_code=422, detail="Cart exceeds profile budget")
    existing = con.execute(
        "SELECT quantity FROM cart_items WHERE cart_id=? AND dish_id=?", (cart_id, dish["id"])
    ).fetchone()
    if existing:
        quantity = existing["quantity"] + data.quantity
        if quantity > 100:
            con.close()
            raise HTTPException(status_code=400, detail="Quantity limit exceeded")
        con.execute("UPDATE cart_items SET quantity=? WHERE cart_id=? AND dish_id=?",
                    (quantity, cart_id, dish["id"]))
    else:
        con.execute("INSERT INTO cart_items(cart_id,dish_id,quantity) VALUES(?,?,?)",
                    (cart_id, dish["id"], data.quantity))
    con.commit()
    con.close()
    return cart_snapshot(user["id"])


@app.delete("/api/cart/items/{dish_id}")
def remove_cart_item(dish_id: str, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    con = connect()
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    if cart:
        con.execute("DELETE FROM cart_items WHERE cart_id=? AND dish_id=?",
                    (cart["id"], dish_id.upper()))
        con.commit()
    con.close()
    return cart_snapshot(user["id"])


@app.patch("/api/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    data: QuantityUpdateModel,
    authorization: Optional[str] = Header(default=None),
):
    user = resolve_user(authorization)
    con = connect()
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    if not cart:
        con.close()
        raise HTTPException(status_code=404, detail="Cart not found")
    dish = con.execute(
        "SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
        "WHERE d.id=?",
        (dish_id.upper(),),
    ).fetchone()
    if not dish:
        con.close()
        raise HTTPException(status_code=404, detail="Dish not found")
    item = con.execute(
        "SELECT quantity FROM cart_items WHERE cart_id=? AND dish_id=?",
        (cart["id"], dish["id"]),
    ).fetchone()
    if not item:
        con.close()
        raise HTTPException(status_code=404, detail="Cart item not found")
    if not dish["is_open"]:
        con.close()
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    dish_allergens = {value.casefold() for value in json.loads(dish["allergens"] or "[]")}
    profile_allergens = {value.casefold() for value in json.loads(user["allergens"] or "[]")}
    if dish_allergens.intersection(profile_allergens):
        con.close()
        raise HTTPException(status_code=422, detail="Dish contains a user allergen")
    diet = (user["diet"] or "any").casefold()
    if diet in {"veg", "vegetarian"} and dish["veg_type"] != "veg":
        con.close()
        raise HTTPException(status_code=422, detail="Dish violates vegetarian constraint")
    if diet == "jain" and not dish["jain_friendly"]:
        con.close()
        raise HTTPException(status_code=422, detail="Dish violates Jain constraint")
    other_total = con.execute(
        "SELECT COALESCE(SUM(ci.quantity*d.price),0) FROM cart_items ci "
        "JOIN dishes d ON d.id=ci.dish_id WHERE ci.cart_id=? AND ci.dish_id<>?",
        (cart["id"], dish["id"]),
    ).fetchone()[0]
    budget = user.get("budget")
    if budget is not None and float(other_total) + float(dish["price"]) * data.quantity > float(budget):
        con.close()
        raise HTTPException(status_code=422, detail="Cart exceeds profile budget")
    con.execute(
        "UPDATE cart_items SET quantity=? WHERE cart_id=? AND dish_id=?",
        (data.quantity, cart["id"], dish["id"]),
    )
    con.commit()
    con.close()
    return cart_snapshot(user["id"])


@app.post("/api/cart/clear")
def clear_cart(authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    con = connect()
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    if cart:
        con.execute("DELETE FROM cart_items WHERE cart_id=?", (cart["id"],))
        con.commit()
    con.close()
    return {"cart_id": cart["id"] if cart else None, "items": [], "total": 0.0}


@app.patch("/api/users/me")
def update_profile(data: ProfileUpdateModel, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No valid profile fields")
    if "allergens" in fields:
        fields["allergens"] = json.dumps(fields["allergens"] or [])
    con = connect()
    set_clause = ", ".join(f"{k}=?" for k in fields)
    con.execute(f"UPDATE users SET {set_clause} WHERE id=?", (*fields.values(), user["id"]))
    con.commit()
    row = con.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    con.close()
    result = rowdict(row)
    result["allergens"] = json.loads(result["allergens"] or "[]")
    return public_user(result)


@app.post("/api/orders/preview")
def preview_order(authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    snapshot = cart_snapshot(user["id"])
    if not snapshot["items"]:
        raise HTTPException(status_code=400, detail="Cart is empty")
    if not (user.get("address") or "").strip():
        raise HTTPException(status_code=422, detail="Add a delivery address before checkout")
    restaurant_ids = {item["restaurant_id"] for item in snapshot["items"]}
    if len(restaurant_ids) != 1:
        raise HTTPException(status_code=400, detail="Cart can contain dishes from only one restaurant")
    con = connect()
    restaurant = con.execute(
        "SELECT * FROM restaurants WHERE id=?", (snapshot["items"][0]["restaurant_id"],)
    ).fetchone()
    con.close()
    if not restaurant or not restaurant["is_open"]:
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    budget = user.get("budget")
    if budget is not None and snapshot["total"] > float(budget):
        raise HTTPException(status_code=422, detail="Cart exceeds profile budget")
    confirmation_id = "CNF-" + secrets.token_hex(16)
    cart_hash = confirmation_hash(snapshot, user)
    con = connect()
    con.execute(
        "INSERT INTO confirmations(id,user_id,cart_hash,total,expires_at,consumed) VALUES(?,?,?,?,?,0)",
        (confirmation_id, user["id"], cart_hash, snapshot["total"],
         (utcnow() + timedelta(minutes=10)).isoformat()),
    )
    con.commit()
    con.close()
    eta = max(item.get("prep_minutes", 25) for item in snapshot["items"]) + 12
    return {
        "confirmation_id": confirmation_id,
        "expires_at": (utcnow() + timedelta(minutes=10)).isoformat(),
        "cart": snapshot,
        "restaurant": rowdict(restaurant),
        "estimated_total": snapshot["total"],
        "estimated_delivery_eta_minutes": eta,
        "requires_explicit_approval": True,
    }


@app.post("/api/orders/place")
def place_order(data: PlaceOrderModel, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    snapshot = cart_snapshot(user["id"])
    con = connect()
    confirmation = con.execute(
        "SELECT * FROM confirmations WHERE id=?",
        (data.confirmation_id,),
    ).fetchone()
    if confirmation is None:
        con.close()
        raise HTTPException(status_code=404, detail="Confirmation not found")
    if confirmation["user_id"] != user["id"]:
        con.close()
        raise HTTPException(status_code=403, detail="Confirmation belongs to another user")
    if confirmation["consumed"]:
        con.close()
        raise HTTPException(status_code=409, detail="Confirmation already consumed")
    if datetime.fromisoformat(confirmation["expires_at"]) <= utcnow():
        con.close()
        raise HTTPException(status_code=410, detail="Confirmation expired")
    if not snapshot["items"]:
        con.close()
        raise HTTPException(status_code=400, detail="Cart is empty")
    cart_hash = confirmation_hash(snapshot, user)
    if confirmation["cart_hash"] != cart_hash:
        con.close()
        raise HTTPException(status_code=409, detail="Cart changed since preview")
    restaurant_id = snapshot["items"][0]["restaurant_id"]
    restaurant = con.execute("SELECT * FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
    if not restaurant or not restaurant["is_open"]:
        con.close()
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    budget = user.get("budget")
    if budget is not None and snapshot["total"] > float(budget):
        con.close()
        raise HTTPException(status_code=422, detail="Cart exceeds profile budget")
    order_id = "ORD-" + secrets.token_hex(8).upper()
    consumed = con.execute(
        "UPDATE confirmations SET consumed=1 WHERE id=? AND consumed=0",
        (data.confirmation_id,),
    )
    if consumed.rowcount != 1:
        con.close()
        raise HTTPException(status_code=409, detail="Confirmation already consumed")
    con.execute(
        "INSERT INTO orders(id,user_id,restaurant_id,status,total,confirmation_id,address,created_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (order_id, user["id"], restaurant_id, "confirmed", snapshot["total"],
         data.confirmation_id, user.get("address") or "", utcnow().isoformat()),
    )
    con.executemany(
        "INSERT INTO order_items(order_id,dish_id,quantity,price) VALUES(?,?,?,?)",
        [(order_id, item["dish_id"], item["quantity"], item["price"]) for item in snapshot["items"]],
    )
    cart = con.execute("SELECT * FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    con.execute("DELETE FROM cart_items WHERE cart_id=?", (cart["id"],))
    con.commit()
    con.close()
    return get_order(order_id, authorization="Bearer " + ("" if authorization is None else bearer_token(authorization)))


@app.post("/api/orders")
def create_order(data: PlaceOrderModel, authorization: Optional[str] = Header(default=None)):
    return place_order(data, authorization)


@app.get("/api/orders/{order_id}")
def get_order(order_id: str, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    con = connect()
    order = con.execute(
        "SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, user["id"])
    ).fetchone()
    if order is None:
        con.close()
        raise HTTPException(status_code=404, detail="Order not found")
    items = con.execute(
        "SELECT oi.*,d.name,d.veg_type,d.allergens FROM order_items oi "
        "JOIN dishes d ON d.id=oi.dish_id WHERE oi.order_id=?",
        (order_id,),
    ).fetchall()
    con.close()
    item_list = []
    for row in items:
        item = rowdict(row)
        item["allergens"] = json.loads(item["allergens"] or "[]")
        item_list.append(item)
    result = rowdict(order)
    result["items"] = item_list
    return result


@app.get("/api/orders/{order_id}/track")
def track_order(order_id: str, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    con = connect()
    order = con.execute("SELECT * FROM orders WHERE id=? AND user_id=?",
                        (order_id, user["id"])).fetchone()
    if order is None:
        con.close()
        raise HTTPException(status_code=404, detail="Order not found")
    if order["status"] not in {"cancelled", "delivered"}:
        elapsed = (utcnow() - datetime.fromisoformat(order["created_at"])).total_seconds()
        status = "preparing" if elapsed < 300 else "out_for_delivery" if elapsed < 900 else "delivered"
    else:
        status = order["status"]
    con.close()
    return {"order_id": order_id, "status": status}


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str, authorization: Optional[str] = Header(default=None)):
    user = resolve_user(authorization)
    con = connect()
    order = con.execute("SELECT * FROM orders WHERE id=? AND user_id=?",
                        (order_id, user["id"])).fetchone()
    if order is None:
        con.close()
        raise HTTPException(status_code=404, detail="Order not found")
    if order["status"] in {"cancelled", "delivered"}:
        con.close()
        raise HTTPException(status_code=409, detail="Order cannot be cancelled")
    con.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
    con.commit()
    con.close()
    return {"order_id": order_id, "status": "cancelled"}


def mcp_tool_call(name: str, arguments: dict, authorization: str):
    if name == "search_restaurants":
        con = connect()
        clauses, params = [], []
        for key, column in (("city", "city"), ("cuisine", "cuisine")):
            if arguments.get(key):
                clauses.append(f"LOWER({column})=LOWER(?)")
                params.append(arguments[key])
        diet = (arguments.get("diet") or "").strip().lower()
        if diet in {"veg", "vegetarian"}:
            clauses.append(
                "EXISTS (SELECT 1 FROM dishes d WHERE d.restaurant_id=restaurants.id "
                "AND d.veg_type='veg')"
            )
        elif diet == "jain":
            clauses.append(
                "EXISTS (SELECT 1 FROM dishes d WHERE d.restaurant_id=restaurants.id "
                "AND d.jain_friendly=1)"
            )
        elif diet == "nonveg":
            clauses.append(
                "EXISTS (SELECT 1 FROM dishes d WHERE d.restaurant_id=restaurants.id "
                "AND d.veg_type='nonveg')"
            )
        if arguments.get("is_open") is not None:
            clauses.append("is_open=?")
            params.append(int(arguments["is_open"]))
        if arguments.get("min_rating") is not None:
            clauses.append("rating>=?")
            params.append(arguments["min_rating"])
        if arguments.get("max_price_band") is not None:
            clauses.append("price_band<=?")
            params.append(arguments["max_price_band"])
        sql = "SELECT id,name,city,cuisine,lat,lng,rating,open_hours,is_open,price_band FROM restaurants"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY rating DESC LIMIT ?"
        params.append(arguments.get("limit", 50))
        rows = con.execute(sql, params).fetchall()
        con.close()
        return [rowdict(row) for row in rows]
    if name == "get_menu":
        menu = get_menu(
            arguments["restaurant_id"],
            veg_only=arguments.get("veg_only", False),
            jain_only=arguments.get("jain_only", False),
            allergen_free=arguments.get("allergen_free", ""),
            max_price=arguments.get("max_price"),
            max_eta=arguments.get("max_eta"),
            limit=arguments.get("limit", 100),
        )
        restaurant = dict(menu["restaurant"])
        restaurant.pop("description", None)
        menu["restaurant"] = restaurant
        return menu
    if name == "add_to_cart":
        return add_cart_item(CartItemModel(**arguments), authorization)
    if name == "view_cart":
        return view_cart(authorization)
    if name == "preview_order":
        return preview_order(authorization)
    if name == "place_order":
        return place_order(PlaceOrderModel(**arguments), authorization)
    if name == "get_order":
        return get_order(arguments["order_id"], authorization)
    if name == "track_order":
        return track_order(arguments["order_id"], authorization)
    if name == "cancel_order":
        return cancel_order(arguments["order_id"], authorization)
    raise HTTPException(status_code=404, detail="Unknown MCP tool")


class MCPRestaurant(TypedDict, total=False):
    id: Required[str]
    name: Required[str]
    city: Required[str]
    cuisine: Required[str]
    rating: Required[float]
    lat: Optional[float]
    lng: Optional[float]
    description: Optional[str]
    open_hours: str
    is_open: bool
    price_band: int


class MCPDish(TypedDict, total=False):
    id: Required[str]
    restaurant_id: Required[str]
    name: Required[str]
    veg_type: Required[str]
    allergens: Required[list[str]]
    price: Required[float]
    rating: Required[float]
    jain_friendly: bool
    spice_level: int
    prep_minutes: int
    delivery_eta_minutes: int
    restaurant: MCPRestaurant


class MCPMenu(TypedDict):
    restaurant: MCPRestaurant
    dishes: list[MCPDish]


class MCPCartItem(TypedDict, total=False):
    dish_id: Required[str]
    name: Required[str]
    quantity: Required[int]
    price: Required[float]
    line_total: Required[float]
    restaurant_id: str
    restaurant_name: str
    allergens: list[str]
    veg_type: str
    prep_minutes: int


class MCPCart(TypedDict):
    cart_id: str
    items: list[MCPCartItem]
    total: float


class MCPPreview(TypedDict):
    confirmation_id: str
    expires_at: str
    cart: MCPCart
    restaurant: MCPRestaurant
    estimated_total: float
    estimated_delivery_eta_minutes: int
    requires_explicit_approval: bool


class MCPOrderItem(TypedDict, total=False):
    id: int
    order_id: Required[str]
    dish_id: Required[str]
    quantity: Required[int]
    price: Required[float]
    name: Required[str]
    veg_type: str
    allergens: list[str]


class MCPOrder(TypedDict, total=False):
    id: Required[str]
    user_id: Required[str]
    restaurant_id: Required[str]
    status: Required[str]
    total: Required[float]
    items: Required[list[MCPOrderItem]]
    confirmation_id: Optional[str]
    address: Optional[str]
    created_at: Optional[str]


class MCPOrderStatus(TypedDict):
    order_id: str
    status: str


def current_mcp_authorization() -> str:
    authorization = mcp_authorization.get()
    if authorization is None:
        raise ToolError("A valid bearer token is required.")
    return authorization


def invoke_mcp_tool(name: str, arguments: dict[str, Any]) -> Any:
    try:
        return mcp_tool_call(name, arguments, current_mcp_authorization())
    except HTTPException as exc:
        raise ToolError(str(exc.detail)) from exc


def mcp_restaurant(value: dict[str, Any]) -> MCPRestaurant:
    result = dict(value)
    if "is_open" in result and result["is_open"] is not None:
        result["is_open"] = bool(result["is_open"])
    return result


def mcp_dish(value: dict[str, Any]) -> MCPDish:
    result = dict(value)
    if "jain_friendly" in result and result["jain_friendly"] is not None:
        result["jain_friendly"] = bool(result["jain_friendly"])
    if result.get("restaurant"):
        result["restaurant"] = mcp_restaurant(result["restaurant"])
    return result


@mcp_server.tool(name="search_restaurants")
def mcp_search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[Literal["any", "veg", "vegetarian", "nonveg", "jain"]] = None,
    is_open: Optional[bool] = None,
    min_rating: Optional[Annotated[float, Field(ge=0, le=5)]] = None,
    max_price_band: Optional[Annotated[int, Field(ge=1, le=4)]] = None,
    limit: Annotated[int, Field(ge=1, le=120)] = 50,
) -> list[MCPRestaurant]:
    """Search restaurants by city, cuisine, dietary preference and constraints."""
    rows = invoke_mcp_tool("search_restaurants", {
        "city": city,
        "cuisine": cuisine,
        "diet": diet,
        "is_open": is_open,
        "min_rating": min_rating,
        "max_price_band": max_price_band,
        "limit": limit,
    })
    return [mcp_restaurant(row) for row in rows]


@mcp_server.tool(name="get_menu")
def mcp_get_menu(
    restaurant_id: str,
    veg_only: bool = False,
    jain_only: bool = False,
    allergen_free: Optional[str] = None,
    max_price: Optional[Annotated[float, Field(ge=0)]] = None,
    max_eta: Optional[Annotated[int, Field(ge=0)]] = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 100,
) -> MCPMenu:
    """Get a restaurant menu with optional diet, allergen, price and ETA filters."""
    menu = invoke_mcp_tool("get_menu", {
        "restaurant_id": restaurant_id,
        "veg_only": veg_only,
        "jain_only": jain_only,
        "allergen_free": allergen_free or "",
        "max_price": max_price,
        "max_eta": max_eta,
        "limit": limit,
    })
    return {
        "restaurant": mcp_restaurant(menu["restaurant"]),
        "dishes": [mcp_dish(dish) for dish in menu["dishes"]],
    }


@mcp_server.tool(name="add_to_cart")
def mcp_add_to_cart(
    dish_id: str,
    quantity: Annotated[int, Field(ge=1, le=100)] = 1,
) -> MCPCart:
    """Add a dish to the authenticated user's cart, enforcing dietary and budget rules."""
    return invoke_mcp_tool("add_to_cart", {"dish_id": dish_id, "quantity": quantity})


@mcp_server.tool(name="view_cart")
def mcp_view_cart() -> MCPCart:
    """View the authenticated user's cart and current total."""
    return invoke_mcp_tool("view_cart", {})


@mcp_server.tool(name="preview_order")
def mcp_preview_order() -> MCPPreview:
    """Preview the cart and create a short-lived confirmation; this never places an order."""
    return invoke_mcp_tool("preview_order", {})


@mcp_server.tool(name="place_order")
def mcp_place_order(confirmation_id: str) -> MCPOrder:
    """Place an order only with an unused, valid confirmation for the current cart."""
    return invoke_mcp_tool("place_order", {"confirmation_id": confirmation_id})


@mcp_server.tool(name="get_order")
def mcp_get_order(order_id: str) -> MCPOrder:
    """Get order details for the authenticated user."""
    return invoke_mcp_tool("get_order", {"order_id": order_id})


@mcp_server.tool(name="track_order")
def mcp_track_order(order_id: str) -> MCPOrderStatus:
    """Get the simulated delivery status for the authenticated user's order."""
    return invoke_mcp_tool("track_order", {"order_id": order_id})


@mcp_server.tool(name="cancel_order")
def mcp_cancel_order(order_id: str) -> MCPOrderStatus:
    """Cancel an eligible order owned by the authenticated user."""
    return invoke_mcp_tool("cancel_order", {"order_id": order_id})


mcp_allowed_hosts = [
    value.strip()
    for value in os.getenv("MCP_ALLOWED_HOSTS", "").split(",")
    if value.strip()
]
mcp_allowed_origins = [
    value.strip()
    for value in os.getenv("MCP_ALLOWED_ORIGINS", "").split(",")
    if value.strip()
]
mcp_transport_security: Optional[TransportSecuritySettings] = None
if mcp_allowed_hosts or mcp_allowed_origins:
    mcp_transport_security = TransportSecuritySettings(
        allowed_hosts=[
            "127.0.0.1:*", "localhost:*", "[::1]:*", *mcp_allowed_hosts
        ],
        allowed_origins=[
            "http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
            *mcp_allowed_origins,
        ],
    )

app.mount(
    "/",
    mcp_server.streamable_http_app(transport_security=mcp_transport_security),
)
