"use client";

import { FormEvent, ReactNode, useEffect, useRef, useState } from "react";

type Dish = {
  id: string;
  name: string;
  price: number;
  rating: number;
  allergens: string[];
  veg_type: string;
  spice_level?: number;
  delivery_eta_minutes?: number;
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    rating: number;
  };
};

type SearchResponse = {
  results: Dish[];
  total_results: number;
  filters: { city?: string | null; max_price?: number | null };
};

type CartItem = {
  dish_id: string;
  name: string;
  restaurant_name: string;
  quantity: number;
  price: number;
  line_total: number;
  allergens: string[];
  veg_type: string;
};

type Cart = { total: number; items: CartItem[] };
type Profile = {
  name?: string | null;
  diet?: string;
  allergens?: string[];
  budget?: number | null;
  city?: string | null;
  address?: string | null;
};
type ProfileDraft = {
  city: string;
  diet: string;
  allergens: string;
  budget: string;
  address: string;
};
type Order = {
  id: string;
  status: string;
  total: number;
  items: Array<{ name: string; quantity: number; price: number }>;
};
type ChatMessage = {
  id: string;
  role: "assistant" | "user";
  text: string;
  dishes?: Dish[];
};
type IconName =
  | "sparkle" | "pin" | "search" | "arrow" | "plus" | "minus" | "cart"
  | "home" | "discover" | "chat" | "user" | "close" | "star" | "leaf"
  | "clock" | "check" | "chevron" | "shield" | "flame" | "location";
type TabName = "home" | "discover" | "assistant" | "cart" | "profile";

const cities = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const cuisinePrompts = ["South Indian", "North Indian", "Biryani", "Chinese", "Healthy"];

function Icon({ name, size = 20, className = "" }: { name: IconName; size?: number; className?: string }) {
  const drawings: Record<IconName, ReactNode> = {
    sparkle: <><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z" /><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z" /></>,
    pin: <><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 4.5 4.5" /></>,
    arrow: <><path d="M4 12h15" /><path d="m13 5 7 7-7 7" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    minus: <path d="M5 12h14" />,
    cart: <><path d="M3 4h2l2.2 11.2a2 2 0 0 0 2 1.6h7.6a2 2 0 0 0 2-1.6L20 8H6" /><circle cx="10" cy="20" r="1" /><circle cx="17" cy="20" r="1" /></>,
    home: <><path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7h-6v7H4a1 1 0 0 1-1-1V10Z" /></>,
    discover: <><circle cx="12" cy="12" r="9" /><path d="m15.8 8.2-2.3 5.3-5.3 2.3 2.3-5.3 5.3-2.3Z" /></>,
    chat: <><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-5.5A7.5 7.5 0 1 1 20 11.5Z" /><path d="M8 11h.01M12 11h.01M16 11h.01" /></>,
    user: <><circle cx="12" cy="8" r="3.5" /><path d="M5 21a7 7 0 0 1 14 0" /></>,
    close: <><path d="m6 6 12 12M18 6 6 18" /></>,
    star: <path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z" />,
    leaf: <><path d="M20 4c-8 0-14 3-14 10a6 6 0 0 0 6 6c7 0 8-8 8-16Z" /><path d="M4 21c3-5 6-8 12-11" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    chevron: <path d="m7 10 5 5 5-5" />,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" /><path d="m9 12 2 2 4-4" /></>,
    flame: <path d="M12 22a7 7 0 0 0 7-7c0-4-3-6-4-10-2 2-3 4-3 6-2-1-3-3-3-5-3 3-4 6-4 9a7 7 0 0 0 7 7Z" />,
    location: <><path d="M3 11a9 9 0 0 1 18 0c0 6-9 11-9 11S3 17 3 11Z" /><circle cx="12" cy="11" r="2.5" /></>,
  };

  return (
    <svg
      aria-hidden="true"
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {drawings[name]}
    </svg>
  );
}

function money(value: number) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
}

function dishIllustration(dish: Dish) {
  const text = `${dish.name} ${dish.restaurant.cuisine}`.toLowerCase();
  if (text.includes("paneer")) return "🧀";
  if (text.includes("biryani")) return "🍛";
  if (text.includes("salad") || text.includes("healthy")) return "🥗";
  if (text.includes("dessert") || text.includes("sweet") || text.includes("cake")) return "🍰";
  if (text.includes("dosa") || text.includes("idli") || text.includes("south indian")) return "🥞";
  if (dish.veg_type === "veg") return "🥬";
  return "🍽️";
}

function newMessage(role: ChatMessage["role"], text: string, dishes?: Dish[]): ChatMessage {
  return { id: `${Date.now()}-${Math.random()}`, role, text, dishes };
}

export default function Home() {
  const [query, setQuery] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([
    newMessage("assistant", "Hey there! What are you craving today? Tell me what sounds good and I’ll find real dishes from nearby menus."),
  ]);
  const [cart, setCart] = useState<Cart>({ total: 0, items: [] });
  const [preview, setPreview] = useState<{
    confirmation_id: string;
    estimated_total: number;
    estimated_delivery_eta_minutes: number;
    requires_explicit_approval: boolean;
    restaurant: { name: string };
  } | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [profileDraft, setProfileDraft] = useState<ProfileDraft>({
    city: "Bengaluru", diet: "any", allergens: "", budget: "", address: "",
  });
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [retryQuery, setRetryQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [traces, setTraces] = useState<string[]>([]);
  const [latestOrder, setLatestOrder] = useState<Order | null>(null);
  const [tracking, setTracking] = useState("");
  const [activeTab, setActiveTab] = useState<TabName>("assistant");
  const [mobilePanel, setMobilePanel] = useState<"cart" | "profile" | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const conversationRef = useRef<HTMLDivElement>(null);

  const configuredApi = process.env.NEXT_PUBLIC_API_URL
    || (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : "");
  const api = configuredApi.replace(/\/+$/, "");

  function authHeaders(accessToken = token, json = true): Record<string, string> {
    return {
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(json ? { "Content-Type": "application/json" } : {}),
    };
  }

  function addTrace(tool: string) {
    setTraces((current) => [...current.slice(-5), tool]);
  }

  async function refreshCart(accessToken = token) {
    if (!accessToken) return;
    const response = await fetch(`${api}/api/cart`, {
      headers: authHeaders(accessToken, false),
    });
    if (response.ok) setCart(await response.json());
  }

  useEffect(() => {
    let cancelled = false;
    async function initialize() {
      try {
        if (!api) throw new Error("Set NEXT_PUBLIC_API_URL before building the production frontend.");
        let accessToken = window.localStorage.getItem("twiggy_token");
        if (accessToken) {
          const validation = await fetch(`${api}/api/users/me`, {
            headers: authHeaders(accessToken, false),
          });
          if (validation.ok) {
            const data: Profile = await validation.json();
            if (!cancelled) setProfile(data);
          } else {
            accessToken = null;
            window.localStorage.removeItem("twiggy_token");
          }
        }
        if (!accessToken) {
          const response = await fetch(`${api}/api/eval/token`);
          if (!response.ok) throw new Error("Could not create a session token");
          const data: { token?: string } = await response.json();
          if (!data.token) throw new Error("Token response was empty");
          accessToken = data.token;
          window.localStorage.setItem("twiggy_token", accessToken);
          const validation = await fetch(`${api}/api/users/me`, {
            headers: authHeaders(accessToken, false),
          });
          if (!validation.ok) throw new Error("Could not validate the new session");
          const currentProfile: Profile = await validation.json();
          if (!cancelled) setProfile(currentProfile);
        }
        if (!cancelled) {
          setToken(accessToken);
          const response = await fetch(`${api}/api/cart`, {
            headers: authHeaders(accessToken, false),
          });
          if (response.ok) setCart(await response.json());
          setError("");
        }
      } catch {
        if (!cancelled) {
          setError(api
            ? "Couldn’t connect to Twiggy right now. Check that the API is running, then retry."
            : "Production API URL is missing. Set NEXT_PUBLIC_API_URL and rebuild the frontend.");
        }
      }
    }
    void initialize();
    return () => { cancelled = true; };
  }, [api]);

  useEffect(() => {
    const conversation = conversationRef.current;
    if (conversation) conversation.scrollTo({ top: conversation.scrollHeight, behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    if (profile) {
      setProfileDraft({
        city: profile.city || "Bengaluru",
        diet: profile.diet || "any",
        allergens: (profile.allergens || []).join(", "),
        budget: profile.budget == null ? "" : String(profile.budget),
        address: profile.address || "",
      });
    }
  }, [profile]);

  async function searchFood(text: string) {
    const cleaned = text.trim();
    if (!cleaned || !token || loading) return;
    setError("");
    setQuery("");
    setRetryQuery("");
    setMessages((current) => [...current, newMessage("user", cleaned)]);
    setLoading(true);
    addTrace("search_dishes");
    try {
      const params = new URLSearchParams({ q: cleaned, limit: "18" });
      const response = await fetch(`${api}/api/search/dishes?${params}`, {
        headers: authHeaders(token, false),
      });
      const data: SearchResponse | { detail?: string } = await response.json();
      if (!response.ok) {
        throw new Error("detail" in data ? data.detail || "Search failed" : "Search failed");
      }
      const result = data as SearchResponse;
      const count = result.total_results;
      const reply = count
        ? `I found ${count} ${count === 1 ? "match" : "matches"}${result.filters.city ? ` around ${result.filters.city}` : ""}. Here are the top-rated options from the catalogue.`
        : "I couldn’t find a menu match for that combination. Try a different dish, city, or budget.";
      setMessages((current) => [...current, newMessage("assistant", reply, result.results)]);
    } catch (cause) {
      const detail = cause instanceof Error ? cause.message : "Search failed. Please try again.";
      setRetryQuery(cleaned);
      setMessages((current) => [...current, newMessage("assistant", `${detail} You can retry your search.`)]);
    } finally {
      setLoading(false);
    }
  }

  async function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await searchFood(query);
  }

  async function addToCart(dish: Dish) {
    if (!token || busy) return;
    setBusy(true);
    setError("");
    addTrace("add_to_cart");
    try {
      const response = await fetch(`${api}/api/cart/items`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ dish_id: dish.id, quantity: 1 }),
      });
      const data: Cart | { detail?: string } = await response.json();
      if (!response.ok) throw new Error("detail" in data ? data.detail || "Couldn’t add this dish" : "Couldn’t add this dish");
      setCart(data as Cart);
      setPreview(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t add this dish. Please retry.");
    } finally {
      setBusy(false);
    }
  }

  async function setQuantity(item: CartItem, quantity: number) {
    if (!token || busy) return;
    setBusy(true);
    setError("");
    try {
      const response = quantity === 0
        ? await fetch(`${api}/api/cart/items/${encodeURIComponent(item.dish_id)}`, {
            method: "DELETE", headers: authHeaders(token, false),
          })
        : await fetch(`${api}/api/cart/items/${encodeURIComponent(item.dish_id)}`, {
            method: "PATCH", headers: authHeaders(), body: JSON.stringify({ quantity }),
          });
      const data: Cart | { detail?: string } = await response.json();
      if (!response.ok) throw new Error("detail" in data ? data.detail || "Couldn’t update your cart" : "Couldn’t update your cart");
      setCart(data as Cart);
      setPreview(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t update your cart.");
    } finally {
      setBusy(false);
    }
  }

  async function previewOrder() {
    if (!token || !cart.items.length || busy) return;
    if (!profile?.address?.trim()) {
      setError("Add a delivery address to your profile before checkout.");
      setMobilePanel("profile");
      return;
    }
    setBusy(true);
    setError("");
    addTrace("preview_order");
    try {
      const response = await fetch(`${api}/api/orders/preview`, {
        method: "POST", headers: authHeaders(),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Couldn’t prepare your order preview");
      setPreview(data);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t prepare your order preview.");
    } finally {
      setBusy(false);
    }
  }

  async function placeOrder() {
    if (!token || !preview?.confirmation_id || busy) return;
    setBusy(true);
    setError("");
    addTrace("place_order");
    try {
      const response = await fetch(`${api}/api/orders/place`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ confirmation_id: preview.confirmation_id }),
      });
      const data: Order & { detail?: string } = await response.json();
      if (!response.ok) throw new Error(data.detail || "Order could not be placed");
      setLatestOrder(data);
      setTracking("");
      setPreview(null);
      await refreshCart();
      setMessages((current) => [...current, newMessage("assistant", `You’re all set! Order ${data.id} is confirmed. I’ll help you keep an eye on it.`)]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Order could not be placed.");
    } finally {
      setBusy(false);
    }
  }

  async function trackOrder() {
    if (!token || !latestOrder || busy) return;
    setBusy(true);
    setError("");
    addTrace("get_order + track_order");
    try {
      const encodedId = encodeURIComponent(latestOrder.id);
      const [orderResponse, trackResponse] = await Promise.all([
        fetch(`${api}/api/orders/${encodedId}`, { headers: authHeaders(token, false) }),
        fetch(`${api}/api/orders/${encodedId}/track`, { headers: authHeaders(token, false) }),
      ]);
      if (!orderResponse.ok || !trackResponse.ok) throw new Error("Couldn’t retrieve your order status");
      const order: Order = await orderResponse.json();
      const status: { status: string } = await trackResponse.json();
      setLatestOrder(order);
      setTracking(status.status);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t retrieve your order status.");
    } finally {
      setBusy(false);
    }
  }

  async function cancelOrder() {
    if (!token || !latestOrder || busy) return;
    setBusy(true);
    setError("");
    addTrace("cancel_order");
    try {
      const response = await fetch(`${api}/api/orders/${encodeURIComponent(latestOrder.id)}/cancel`, {
        method: "POST", headers: authHeaders(token, false),
      });
      const data: { status?: string; detail?: string } = await response.json();
      if (!response.ok) throw new Error(data.detail || "Order can no longer be cancelled");
      setLatestOrder({ ...latestOrder, status: data.status || "cancelled" });
      setTracking(data.status || "cancelled");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Order can no longer be cancelled.");
    } finally {
      setBusy(false);
    }
  }

  function openProfile() {
    setActiveTab("profile");
    setMobilePanel("profile");
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || busy) return;
    const budget = profileDraft.budget.trim() ? Number(profileDraft.budget) : null;
    if (budget !== null && (!Number.isFinite(budget) || budget < 0)) {
      setError("Enter a valid non-negative budget.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${api}/api/users/me`, {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({
          city: profileDraft.city,
          diet: profileDraft.diet,
          allergens: profileDraft.allergens.split(",").map((item) => item.trim().toLowerCase()).filter(Boolean),
          budget,
          address: profileDraft.address.trim() || null,
        }),
      });
      const data: Profile & { detail?: string } = await response.json();
      if (!response.ok) throw new Error(data.detail || "Couldn’t save preferences");
      setProfile(data);
      setMobilePanel(null);
      setActiveTab("assistant");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t save preferences.");
    } finally {
      setBusy(false);
    }
  }

  async function changeCity(city: string) {
    if (!token) return;
    setProfile((current) => current ? { ...current, city } : current);
    try {
      const response = await fetch(`${api}/api/users/me`, {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({ city }),
      });
      if (!response.ok) throw new Error("Couldn’t update your delivery area");
      setProfile(await response.json());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t update your delivery area.");
    }
  }

  function navigate(tab: TabName) {
    setActiveTab(tab);
    if (tab === "cart") setMobilePanel("cart");
    else if (tab === "profile") setMobilePanel("profile");
    else {
      setMobilePanel(null);
      if (tab === "home") window.scrollTo({ top: 0, behavior: "smooth" });
      if (tab === "discover" || tab === "assistant") {
        window.setTimeout(() => inputRef.current?.focus(), 80);
      }
    }
  }

  const navItems: Array<{ id: TabName; label: string; icon: IconName }> = [
    { id: "home", label: "Home", icon: "home" },
    { id: "discover", label: "Discover", icon: "discover" },
    { id: "assistant", label: "Genie", icon: "sparkle" },
    { id: "cart", label: "Cart", icon: "cart" },
    { id: "profile", label: "Profile", icon: "user" },
  ];

  function cartContents(className = "") {
    return (
      <div className={className}>
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-stone-900">Your cart</h2>
            <p className="mt-0.5 text-xs text-stone-500">{cart.items.length} {cart.items.length === 1 ? "item" : "items"}</p>
          </div>
          {mobilePanel && (
            <button type="button" aria-label="Close cart" onClick={() => setMobilePanel(null)} className="icon-button">
              <Icon name="close" />
            </button>
          )}
        </div>
        {cart.items.length === 0 ? (
          <div className="rounded-2xl bg-stone-50 px-5 py-8 text-center">
            <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-emerald-50 text-emerald-700"><Icon name="cart" size={23} /></span>
            <p className="mt-3 font-semibold text-stone-800">Your cart is taking a little break</p>
            <p className="mt-1 text-sm text-stone-500">Find something delicious and it’ll show up here.</p>
            <button type="button" onClick={() => navigate("discover")} className="mt-4 text-sm font-bold text-emerald-700 hover:text-emerald-800">
              Explore the menu <span aria-hidden="true">→</span>
            </button>
          </div>
        ) : (
          <>
            <div className="space-y-4">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="flex gap-3">
                  <div className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-amber-50 to-orange-100 text-2xl">
                    {item.veg_type === "veg" ? "🥬" : "🍽️"}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-stone-900">{item.name}</p>
                        <p className="mt-0.5 truncate text-xs text-stone-500">{item.restaurant_name}</p>
                      </div>
                      <span className="whitespace-nowrap text-sm font-bold text-stone-900">{money(item.line_total)}</span>
                    </div>
                    <div className="mt-2 inline-flex items-center gap-3 rounded-full border border-stone-200 px-2 py-1">
                      <button type="button" aria-label={`Remove one ${item.name}`} disabled={busy} onClick={() => void setQuantity(item, item.quantity - 1)} className="quantity-button">
                        <Icon name="minus" size={14} />
                      </button>
                      <span className="min-w-4 text-center text-xs font-semibold">{item.quantity}</span>
                      <button type="button" aria-label={`Add one ${item.name}`} disabled={busy} onClick={() => void setQuantity(item, item.quantity + 1)} className="quantity-button">
                        <Icon name="plus" size={14} />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-5 border-t border-stone-100 pt-4">
              <div className="flex justify-between text-sm text-stone-600"><span>Subtotal</span><span>{money(cart.total)}</span></div>
              <div className="mt-3 flex justify-between text-base font-bold text-stone-900"><span>Estimated total</span><span>{money(cart.total)}</span></div>
              {profile?.budget != null && (
                <p className={`mt-2 flex items-center gap-1.5 text-xs ${cart.total <= profile.budget ? "text-emerald-700" : "text-rose-700"}`}>
                  <Icon name={cart.total <= profile.budget ? "check" : "shield"} size={14} />
                  {cart.total <= profile.budget
                    ? `Within your ${money(profile.budget)} budget`
                    : `Over your ${money(profile.budget)} budget`}
                </p>
              )}
              <p className="mt-2 text-[11px] leading-relaxed text-stone-400">Delivery fees are not currently modeled in this catalogue estimate.</p>
              <button type="button" onClick={() => void previewOrder()} disabled={!token || busy || cart.items.length === 0} className="primary-button mt-4 w-full">
                {busy ? "Preparing…" : "Review your order"} <Icon name="arrow" size={17} />
              </button>
            </div>
          </>
        )}
        {preview && (
          <div className="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
            <div className="flex items-start gap-3">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-emerald-100 text-emerald-700"><Icon name="shield" size={18} /></span>
              <div>
                <h3 className="font-bold text-emerald-950">Your approval is needed</h3>
                <p className="mt-1 text-sm leading-relaxed text-emerald-900/80">Order from {preview.restaurant.name}. Estimated delivery in {preview.estimated_delivery_eta_minutes} min.</p>
              </div>
            </div>
            <div className="mt-3 rounded-xl bg-white/80 p-3 text-sm">
              <div className="flex justify-between text-stone-600"><span>Deliver to</span><button type="button" onClick={openProfile} className="font-semibold text-emerald-700">Edit</button></div>
              <p className="mt-1 font-medium text-stone-900">{profile?.address || "Add a delivery address in Profile"}</p>
              <p className="mt-1 flex items-center gap-1 text-xs text-stone-500"><Icon name="shield" size={13} />Diet and allergen preferences are applied</p>
              <div className="mt-3 flex justify-between border-t border-stone-100 pt-3 font-bold text-stone-900"><span>Total</span><span>{money(preview.estimated_total)}</span></div>
            </div>
            <button type="button" onClick={() => void placeOrder()} disabled={busy || !preview.requires_explicit_approval} className="primary-button mt-3 w-full">
              {busy ? "Placing order…" : `Approve & place order · ${money(preview.estimated_total)}`}
            </button>
            <button type="button" onClick={() => setPreview(null)} className="mt-3 w-full py-2 text-sm font-semibold text-stone-600 hover:text-stone-900">Not now</button>
          </div>
        )}
        {latestOrder && (
          <div className="mt-5 rounded-2xl border border-stone-200 bg-white p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">Latest order</p>
                <h3 className="mt-1 font-bold text-stone-900">{latestOrder.id}</h3>
              </div>
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold capitalize text-emerald-800">{tracking || latestOrder.status.replace(/_/g, " ")}</span>
            </div>
            <button type="button" disabled={busy} onClick={() => void trackOrder()} className="mt-3 w-full rounded-xl border border-stone-200 px-3 py-2.5 text-sm font-semibold text-stone-700 hover:border-emerald-300 hover:text-emerald-800">
              {busy ? "Checking…" : "Refresh order status"}
            </button>
            {["confirmed", "preparing"].includes(tracking || latestOrder.status) && (
              <button type="button" disabled={busy} onClick={() => void cancelOrder()} className="mt-2 w-full py-2 text-sm font-medium text-rose-700 hover:text-rose-800">Cancel order</button>
            )}
          </div>
        )}
      </div>
    );
  }

  function profileForm() {
    return (
      <form onSubmit={saveProfile} className="space-y-4">
        <div className="flex items-start justify-between">
          <div>
            <p className="eyebrow">Your preferences</p>
            <h2 className="mt-1 text-xl font-bold text-stone-900">Make it yours</h2>
          </div>
          {mobilePanel && (
            <button type="button" aria-label="Close profile" onClick={() => setMobilePanel(null)} className="icon-button">
              <Icon name="close" />
            </button>
          )}
        </div>
        {!profile?.address?.trim() && (
          <p className="rounded-xl bg-amber-50 px-3 py-2.5 text-xs leading-relaxed text-amber-900">
            Add a delivery address to review and place an order.
          </p>
        )}
        <label className="field-label">Delivery city
          <select value={profileDraft.city} onChange={(event) => setProfileDraft({ ...profileDraft, city: event.target.value })} className="field-input">
            {cities.map((city) => <option key={city}>{city}</option>)}
          </select>
        </label>
        <label className="field-label">Food preference
          <select value={profileDraft.diet} onChange={(event) => setProfileDraft({ ...profileDraft, diet: event.target.value })} className="field-input">
            <option value="any">No preference</option>
            <option value="veg">Vegetarian</option>
            <option value="nonveg">Non-vegetarian</option>
            <option value="jain">Jain</option>
          </select>
        </label>
        <label className="field-label">Allergens to avoid
          <input value={profileDraft.allergens} onChange={(event) => setProfileDraft({ ...profileDraft, allergens: event.target.value })} className="field-input" placeholder="e.g. peanuts, dairy" />
          <span className="mt-1 block text-xs font-normal text-stone-500">Separate multiple allergens with commas.</span>
        </label>
        <label className="field-label">Meal budget
          <div className="relative">
            <span className="absolute left-3 top-3 text-sm text-stone-400">₹</span>
            <input type="number" min="0" step="1" value={profileDraft.budget} onChange={(event) => setProfileDraft({ ...profileDraft, budget: event.target.value })} className="field-input pl-8" placeholder="No limit" />
          </div>
        </label>
        <label className="field-label">Delivery address
          <textarea rows={2} value={profileDraft.address} onChange={(event) => setProfileDraft({ ...profileDraft, address: event.target.value })} className="field-input resize-y" placeholder="Add your delivery address" />
        </label>
        <button type="submit" disabled={busy || !token} className="primary-button w-full">{busy ? "Saving…" : "Save preferences"}</button>
      </form>
    );
  }

  return (
    <div className="min-h-screen bg-[#fbfaf7] pb-32 text-stone-900 lg:pb-8">
      <header className="sticky top-0 z-30 border-b border-stone-200/70 bg-[#fbfaf7]/95 backdrop-blur-xl">
        <div className="mx-auto flex h-[68px] max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <button type="button" onClick={() => navigate("home")} className="flex min-w-0 items-center gap-2.5 text-left" aria-label="Twiggy Genie home">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-emerald-700 text-white shadow-sm shadow-emerald-900/15">
              <Icon name="sparkle" size={23} />
            </span>
            <span className="min-w-0">
              <span className="block text-[14px] font-extrabold leading-tight tracking-tight text-stone-900 sm:text-[16px]">twiggy<span className="text-emerald-700"> genie</span></span>
              <span className="hidden text-[10px] font-medium tracking-wide text-stone-500 sm:block">GOOD FOOD, JUST ASK</span>
            </span>
          </button>

          <div className="flex items-center gap-2 sm:gap-3">
            <label className="flex min-w-0 items-center gap-1 rounded-full border border-stone-200 bg-white px-2 py-2 sm:gap-1.5 sm:px-3">
              <Icon name="pin" size={16} className="shrink-0 text-emerald-700" />
              <span className="hidden text-[10px] font-semibold uppercase tracking-wide text-stone-400 sm:inline">Deliver to</span>
              <select
                aria-label="Delivery city"
                value={profile?.city || "Bengaluru"}
                onChange={(event) => void changeCity(event.target.value)}
                className="max-w-[78px] cursor-pointer appearance-none bg-transparent text-xs font-bold text-stone-800 outline-none sm:max-w-[120px] sm:text-sm"
              >
                {cities.map((city) => <option key={city}>{city}</option>)}
              </select>
              <Icon name="chevron" size={13} className="shrink-0 text-stone-400" />
            </label>
            <button type="button" onClick={openProfile} aria-label="Open profile and preferences" className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-emerald-100 bg-emerald-50 text-sm font-bold text-emerald-800 transition hover:bg-emerald-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 sm:h-10 sm:w-10">
              {(profile?.name?.trim()?.[0] || "G").toUpperCase()}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-6 px-4 pb-10 pt-5 sm:px-6 sm:pt-8 lg:grid-cols-[minmax(0,1fr)_360px] lg:gap-8 lg:px-8 lg:pt-10">
        <section className="min-w-0">
          <div className="mb-6">
            <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
              <Icon name="sparkle" size={14} /> Your personal food genie
            </div>
            <h1 className="max-w-2xl text-[30px] font-extrabold leading-[1.12] tracking-[-0.04em] text-stone-950 sm:text-4xl lg:text-[42px]">
              Hey there! What are you <span className="text-emerald-700">craving today?</span>
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-stone-600 sm:text-base">
              Tell Twiggy what you’re hungry for. I’ll find real dishes that fit your mood and your menu.
            </p>
          </div>

          <form onSubmit={submitSearch} className="search-box group flex items-center gap-2 p-2">
            <Icon name="search" size={21} className="ml-2 shrink-0 text-emerald-700" />
            <input
              ref={inputRef}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              disabled={!token || loading}
              aria-label="Describe the food you want"
              className="min-w-0 flex-1 bg-transparent px-1 py-2.5 text-sm text-stone-900 outline-none placeholder:text-stone-400 sm:text-base"
              placeholder="Try “spicy paneer under ₹300”…"
            />
            <button type="submit" disabled={!token || loading || !query.trim()} aria-label="Search dishes" className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-emerald-700 text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-40">
              {loading ? <span className="spinner" /> : <Icon name="arrow" size={20} />}
            </button>
          </form>

          <div className="mt-3 flex items-start gap-2">
            <span className="mt-1 shrink-0 text-[11px] font-semibold text-stone-400">TRY</span>
            <div className="flex flex-wrap gap-2">
              {["Find Paneer dishes", "Vegetarian food under ₹300", "Something spicy", "Healthy meals near me"].map((prompt) => (
                <button type="button" key={prompt} onClick={() => void searchFood(prompt)} disabled={!token || loading} className="prompt-chip">{prompt}</button>
              ))}
            </div>
          </div>

          <div className="mt-5 flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            <button type="button" onClick={() => void searchFood("Vegetarian food")} disabled={!token || loading} className="shortcut-chip"><Icon name="leaf" size={15} /> Veg</button>
            <button type="button" onClick={() => void searchFood("Jain food")} disabled={!token || loading} className="shortcut-chip"><Icon name="shield" size={15} /> Jain</button>
            <button type="button" onClick={() => void searchFood("Spicy food")} disabled={!token || loading} className="shortcut-chip"><Icon name="flame" size={15} /> Spicy</button>
            <button type="button" onClick={() => void searchFood("Vegetarian food under ₹200")} disabled={!token || loading} className="shortcut-chip whitespace-nowrap">Under ₹200</button>
            {cuisinePrompts.map((cuisine) => (
              <button type="button" key={cuisine} onClick={() => void searchFood(cuisine)} disabled={!token || loading} className="shortcut-chip whitespace-nowrap">{cuisine}</button>
            ))}
          </div>

          {error && (
            <div role="alert" className="mt-4 flex items-start justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
              <span>{error}</span>
              {!token && <button type="button" onClick={() => window.location.reload()} className="shrink-0 font-bold underline underline-offset-2">Retry</button>}
              {token && <button type="button" onClick={() => setError("")} aria-label="Dismiss error" className="shrink-0"><Icon name="close" size={17} /></button>}
            </div>
          )}

          <section aria-label="Genie conversation" className="mt-6 overflow-hidden rounded-[24px] border border-stone-200/80 bg-white shadow-[0_8px_32px_rgba(28,35,28,0.04)]">
            <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3.5 sm:px-5">
              <div className="flex items-center gap-3">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-700 text-white"><Icon name="sparkle" size={20} /></span>
                <div>
                  <p className="text-sm font-bold text-stone-900">Genie</p>
                  <p className="flex items-center gap-1 text-[11px] text-stone-500"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Menus ready to explore</p>
                </div>
              </div>
              <span className="hidden rounded-full bg-stone-50 px-2.5 py-1 text-[10px] font-semibold text-stone-500 sm:inline">CATALOGUE-POWERED</span>
            </div>

            <div ref={conversationRef} className="conversation-scroll max-h-[58vh] min-h-[290px] space-y-5 overflow-y-auto p-4 sm:max-h-[62vh] sm:p-5">
              {messages.map((entry) => (
                <div key={entry.id} className={entry.role === "user" ? "flex justify-end" : "flex justify-start"}>
                  <div className={`max-w-[92%] sm:max-w-[88%] ${entry.role === "user" ? "flex flex-col items-end" : ""}`}>
                    <div className={`message-bubble ${entry.role === "user" ? "user-bubble" : "assistant-bubble"}`}>
                      {entry.role === "assistant" && <span className="mb-1.5 block text-[10px] font-bold uppercase tracking-wider text-emerald-800/70">Twiggy Genie</span>}
                      <p className="text-sm leading-relaxed">{entry.text}</p>
                      {entry.role === "assistant" && retryQuery && entry.text.endsWith("You can retry your search.") && (
                        <button type="button" onClick={() => void searchFood(retryQuery)} disabled={loading} className="mt-2 inline-flex items-center gap-1 text-xs font-bold text-emerald-800 underline underline-offset-2">
                          Retry search <Icon name="arrow" size={13} />
                        </button>
                      )}
                    </div>
                    {entry.dishes && entry.dishes.length > 0 && (
                      <div className="mt-3 grid w-full gap-3 sm:grid-cols-2">
                        {entry.dishes.map((dish) => (
                          <article key={dish.id} className="dish-card overflow-hidden rounded-2xl border border-stone-200/90 bg-white">
                            <div className="dish-art flex h-[112px] items-end justify-between px-4 pb-3">
                              <span className="grid h-[58px] w-[58px] place-items-center rounded-2xl border border-white/80 bg-white/80 text-4xl shadow-sm" aria-hidden="true">{dishIllustration(dish)}</span>
                              <span className="flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1 text-xs font-bold text-stone-800 shadow-sm"><Icon name="star" size={13} className="fill-amber-400 text-amber-500" />{dish.rating.toFixed(1)}</span>
                            </div>
                            <div className="p-3.5">
                              <div className="flex items-start justify-between gap-2">
                                <div className="min-w-0">
                                  <h3 className="line-clamp-1 text-sm font-bold text-stone-900">{dish.name}</h3>
                                  <p className="mt-1 line-clamp-1 text-xs text-stone-500">{dish.restaurant.name} · {dish.restaurant.cuisine}</p>
                                </div>
                                <span className={`food-mark ${dish.veg_type === "veg" ? "food-mark-veg" : "food-mark-nonveg"}`} title={dish.veg_type === "veg" ? "Vegetarian" : dish.veg_type}>{dish.veg_type === "veg" ? <Icon name="leaf" size={12} /> : <span className="h-1.5 w-1.5 rounded-full bg-rose-600" />}</span>
                              </div>
                              <div className="mt-3 flex items-center justify-between gap-2">
                                <div>
                                  <p className="text-base font-extrabold text-stone-900">{money(dish.price)}</p>
                                  <p className="mt-0.5 flex items-center gap-1 text-[10px] text-stone-500"><Icon name="clock" size={12} />{dish.delivery_eta_minutes ?? "—"} min</p>
                                </div>
                                <button type="button" onClick={() => void addToCart(dish)} disabled={!token || busy} className="add-button">
                                  <Icon name="plus" size={15} /> Add
                                </button>
                              </div>
                              <p className="mt-3 min-h-4 truncate text-[10px] text-stone-400" title={dish.allergens.length ? `Listed allergens: ${dish.allergens.join(", ")}` : "No allergens listed in the catalogue"}>
                                {dish.allergens.length ? `Contains: ${dish.allergens.join(", ")}` : "No listed allergens"}
                              </p>
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {loading && (
                <div className="flex items-center gap-2.5">
                  <span className="grid h-8 w-8 place-items-center rounded-xl bg-emerald-50 text-emerald-700"><Icon name="sparkle" size={16} /></span>
                  <div className="flex items-center gap-1 rounded-2xl bg-stone-100 px-4 py-3" role="status" aria-label="Twiggy is searching">
                    <span className="typing-dot" /><span className="typing-dot delay-1" /><span className="typing-dot delay-2" />
                    <span className="ml-2 text-xs text-stone-500">Finding a good match…</span>
                  </div>
                </div>
              )}
            </div>

            <form onSubmit={submitSearch} className="border-t border-stone-100 bg-white p-3 sm:p-4">
              <div className="flex items-center gap-2 rounded-2xl border border-stone-200 bg-[#fbfaf7] p-1.5 pl-3 transition focus-within:border-emerald-400 focus-within:ring-2 focus-within:ring-emerald-100">
                <input
                  ref={inputRef}
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  disabled={!token || loading}
                  aria-label="Message Twiggy Genie"
                  className="min-w-0 flex-1 bg-transparent py-2 text-sm outline-none placeholder:text-stone-400"
                  placeholder="Ask Genie for something delicious…"
                />
                <button type="submit" disabled={!token || loading || !query.trim()} aria-label="Send message" className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-emerald-700 text-white transition hover:bg-emerald-800 disabled:opacity-40">
                  <Icon name="arrow" size={18} />
                </button>
              </div>
              <p className="mt-2 text-center text-[10px] text-stone-400">Real menu results · Your dietary preferences are respected</p>
            </form>
          </section>

          {traces.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-2 px-1">
              <span className="text-[10px] font-bold uppercase tracking-wide text-stone-400">Recent actions</span>
              {traces.map((tool, index) => <code key={`${tool}-${index}`} className="rounded-full bg-stone-100 px-2.5 py-1 text-[10px] text-stone-600">{tool}</code>)}
            </div>
          )}

          {latestOrder && (
            <div className="mt-5 rounded-2xl border border-emerald-100 bg-emerald-50/70 p-4 sm:hidden">
              <p className="text-xs font-bold uppercase tracking-wide text-emerald-800">Order update</p>
              <p className="mt-1 font-bold text-stone-900">{latestOrder.id}</p>
              <p className="mt-1 text-sm capitalize text-stone-600">{tracking || latestOrder.status.replace(/_/g, " ")}</p>
              <button type="button" onClick={() => void trackOrder()} className="mt-2 text-sm font-bold text-emerald-800">Refresh status →</button>
            </div>
          )}
        </section>

        <aside className="hidden lg:block">
          <div className="sticky top-[88px] space-y-4">
            <div className="overflow-hidden rounded-[24px] border border-stone-200/80 bg-white p-5 shadow-[0_8px_32px_rgba(28,35,28,0.04)]">
              {cartContents()}
            </div>
            <div className="rounded-2xl border border-emerald-100 bg-emerald-50/70 p-4">
              <div className="flex items-start gap-3">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-emerald-700"><Icon name="shield" size={17} /></span>
                <div>
                  <p className="text-sm font-bold text-emerald-950">Made for your table</p>
                  <p className="mt-1 text-xs leading-relaxed text-emerald-900/75">Dietary needs and allergens are checked against the menu before anything goes in your cart.</p>
                </div>
              </div>
            </div>
          </div>
        </aside>
      </main>

      {cart.items.length > 0 && (
        <button type="button" onClick={() => { setActiveTab("cart"); setMobilePanel("cart"); }} className="mobile-cart-summary fixed inset-x-3 z-40 flex items-center justify-between rounded-2xl bg-emerald-800 px-4 py-3 text-white shadow-xl shadow-emerald-950/20 lg:hidden">
          <span className="flex items-center gap-2.5">
            <span className="grid h-8 w-8 place-items-center rounded-xl bg-white/15"><Icon name="cart" size={17} /></span>
            <span><b className="block text-sm">{cart.items.reduce((total, item) => total + item.quantity, 0)} items</b><small className="text-[10px] text-emerald-100">View your cart</small></span>
          </span>
          <span className="flex items-center gap-2 text-sm font-bold">{money(cart.total)} <Icon name="arrow" size={17} /></span>
        </button>
      )}

      <nav aria-label="Main navigation" className="mobile-nav fixed inset-x-0 bottom-0 z-40 border-t border-stone-200/80 bg-white/95 px-2 pb-[max(env(safe-area-inset-bottom),8px)] pt-2 backdrop-blur-xl lg:hidden">
        <div className="mx-auto flex max-w-lg items-center justify-around">
          {navItems.map((item) => (
            <button type="button" key={item.id} aria-label={item.label} aria-current={activeTab === item.id ? "page" : undefined} onClick={() => navigate(item.id)} className={`nav-item ${activeTab === item.id ? "nav-item-active" : ""}`}>
              <span className="relative">
                <Icon name={item.icon} size={20} />
                {item.id === "cart" && cart.items.length > 0 && <span className="nav-badge">{cart.items.reduce((sum, entry) => sum + entry.quantity, 0)}</span>}
              </span>
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      </nav>

      {mobilePanel && (
        <div className="fixed inset-0 z-50 flex items-end bg-stone-950/35 backdrop-blur-[2px] lg:items-center lg:justify-center lg:p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) setMobilePanel(null); }}>
          <section aria-modal="true" role="dialog" aria-label={mobilePanel === "cart" ? "Your cart" : "Profile and preferences"} className="bottom-sheet w-full max-h-[88dvh] overflow-y-auto rounded-t-[28px] bg-white p-5 pb-[max(env(safe-area-inset-bottom),20px)] shadow-2xl sm:mx-auto sm:max-w-lg lg:rounded-[28px]">
            <div className="mx-auto mb-5 h-1 w-10 rounded-full bg-stone-200" />
            {mobilePanel === "cart" ? cartContents() : profileForm()}
          </section>
        </div>
      )}

      <div className="sr-only" aria-live="polite">{loading ? "Searching the menu" : ""}{tracking ? ` Order status: ${tracking}` : ""}</div>
    </div>
  );
}
