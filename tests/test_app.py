import secrets

from fastapi.testclient import TestClient

from app import app, connect


client = TestClient(app)
token = client.get("/api/eval/token").json()["token"]
headers = {"Authorization": f"Bearer {token}"}


def test_token_and_discovery():
    token = client.get("/api/eval/token")
    assert token.status_code == 200
    restaurants = client.get("/api/restaurants", params={"city": "Bengaluru", "is_open": True},
                             headers=headers)
    assert restaurants.status_code == 200
    assert restaurants.json()


def test_conversational_catalogue_search_filters_real_dishes():
    paneer = client.get("/api/search/dishes", params={"q": "Paneer"}, headers=headers).json()
    partial = client.get("/api/search/dishes", params={"q": "pANeE"}, headers=headers).json()
    phrase = client.get(
        "/api/search/dishes", params={"q": "Show me Paneer dishes"}, headers=headers
    ).json()
    client.patch("/api/users/me", headers=headers, json={"diet": "nonveg"})
    veg_paneer = client.get(
        "/api/search/dishes", params={"q": "Vegetarian Paneer dishes"}, headers=headers
    ).json()
    client.patch("/api/users/me", headers=headers, json={"diet": "any"})
    spicy_budget = client.get(
        "/api/search/dishes",
        params={"q": "Spicy Paneer under " + chr(0x20B9) + "300"},
        headers=headers,
    ).json()
    bengaluru = client.get(
        "/api/search/dishes", params={"q": "Paneer in Bengaluru"}, headers=headers
    ).json()
    nut_free = client.get(
        "/api/search/dishes", params={"q": "Food without nuts"}, headers=headers
    ).json()
    cheapest = client.get(
        "/api/search/dishes", params={"q": "Cheapest vegetarian food"}, headers=headers
    ).json()

    assert paneer["total_results"] > 0
    assert all("paneer" in dish["name"].lower() for dish in paneer["results"])
    assert partial["total_results"] > 0
    assert all("paneer" in dish["name"].lower() for dish in partial["results"])
    assert phrase["total_results"] == paneer["total_results"]
    assert all(dish["veg_type"] == "veg" for dish in veg_paneer["results"])
    assert spicy_budget["total_results"] > 0
    assert all(
        dish["spice_level"] >= 4 and dish["price"] <= 300
        for dish in spicy_budget["results"]
    )
    assert all(dish["restaurant"]["city"] == "Bengaluru" for dish in bengaluru["results"])
    assert all(
        not {"peanut", "tree_nut"}.intersection(dish["allergens"])
        for dish in nut_free["results"]
    )
    prices = [dish["price"] for dish in cheapest["results"]]
    assert prices == sorted(prices)
    assert all(dish["veg_type"] == "veg" for dish in cheapest["results"])


def test_cart_quantity_update_and_remove():
    client.post("/api/cart/clear", headers=headers)
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": "D0007"}).status_code == 200
    updated = client.patch("/api/cart/items/D0007", headers=headers,
                           json={"quantity": 2})
    assert updated.status_code == 200
    assert updated.json()["items"][0]["quantity"] == 2
    removed = client.delete("/api/cart/items/D0007", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["items"] == []


def test_confirmation_must_be_consumed_once():
    client.post("/api/cart/clear", headers=headers)
    client.patch("/api/users/me", headers=headers, json={"address": "Test delivery address"})
    added = client.post("/api/cart/items", headers=headers,
                        json={"dish_id": "D0007", "quantity": 1})
    assert added.status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]
    placed = client.post("/api/orders/place", headers=headers,
                         json={"confirmation_id": confirmation_id})
    assert placed.status_code == 200
    order_id = placed.json()["id"]
    assert client.get(f"/api/orders/{order_id}", headers=headers).status_code == 200
    assert client.get(f"/api/orders/{order_id}/track", headers=headers).status_code == 200
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers).json()["status"] == "cancelled"
    assert client.get(f"/api/orders/{order_id}/track", headers=headers).json()["status"] == "cancelled"
    duplicate = client.post("/api/orders/place", headers=headers,
                            json={"confirmation_id": confirmation_id})
    assert duplicate.status_code == 409


def test_confirmation_is_invalidated_when_checkout_constraints_change():
    original = client.get("/api/users/me", headers=headers).json()
    client.post("/api/cart/clear", headers=headers)
    client.patch("/api/users/me", headers=headers, json={
        "diet": "any", "allergens": [], "budget": None, "address": "Old address"
    })
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": "D0002"}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    client.patch("/api/users/me", headers=headers, json={"diet": "veg"})
    changed = client.post("/api/orders/place", headers=headers, json={
        "confirmation_id": preview.json()["confirmation_id"]
    })
    assert changed.status_code == 409
    client.patch("/api/users/me", headers=headers, json={
        "diet": original["diet"], "allergens": original["allergens"],
        "budget": original["budget"], "address": original["address"],
    })
    client.post("/api/cart/clear", headers=headers)


def test_confirmation_expiry_and_user_binding():
    client.post("/api/cart/clear", headers=headers)
    client.patch("/api/users/me", headers=headers, json={"address": "Test delivery address"})
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": "D0007"}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]

    other_token = client.get("/api/eval/token").json()["token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    wrong_user = client.post("/api/orders/place", headers=other_headers, json={
        "confirmation_id": confirmation_id
    })
    assert wrong_user.status_code == 403

    con = connect()
    con.execute(
        "UPDATE confirmations SET expires_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", confirmation_id),
    )
    con.commit()
    con.close()
    expired = client.post("/api/orders/place", headers=headers, json={
        "confirmation_id": confirmation_id
    })
    assert expired.status_code == 410
    client.post("/api/cart/clear", headers=headers)


def test_eval_tokens_are_unique_and_have_separate_carts():
    first_token = client.get("/api/eval/token").json()["token"]
    second_token = client.get("/api/eval/token").json()["token"]
    assert first_token != second_token
    first_headers = {"Authorization": f"Bearer {first_token}"}
    second_headers = {"Authorization": f"Bearer {second_token}"}
    assert client.post("/api/cart/items", headers=first_headers,
                       json={"dish_id": "D0007"}).status_code == 200
    assert client.get("/api/cart", headers=second_headers).json()["items"] == []
    assert client.post("/api/cart/items", headers=second_headers,
                       json={"dish_id": "D0007"}).status_code == 200
    assert client.post("/api/orders/preview", headers=second_headers).status_code == 422


def test_registration_hashes_password_and_login_checks_it():
    email = f"{secrets.token_hex(6)}@example.test"
    registered = client.post("/api/auth/register", json={
        "email": email, "password": "audit-password"
    })
    assert registered.status_code == 200
    login = client.post("/api/auth/login", json={
        "email": email, "password": "audit-password"
    })
    assert login.status_code == 200
    invalid = client.post("/api/auth/login", json={
        "email": email, "password": "wrong-password"
    })
    assert invalid.status_code == 401


def test_cart_enforces_profile_allergen_and_budget_constraints():
    original = client.get("/api/users/me", headers=headers).json()
    client.post("/api/cart/clear", headers=headers)
    client.patch("/api/users/me", headers=headers, json={
        "diet": "any", "allergens": ["peanut"], "budget": 200
    })
    con = connect()
    peanut_dish = con.execute(
        "SELECT id FROM dishes WHERE allergens LIKE '%peanut%' LIMIT 1"
    ).fetchone()["id"]
    con.close()
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": peanut_dish}).status_code == 422
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": "D0007"}).status_code == 422
    client.patch("/api/users/me", headers=headers, json={
        "diet": original["diet"],
        "allergens": original["allergens"],
        "budget": original["budget"],
    })


def test_invalid_profile_and_cart_inputs_are_rejected():
    assert client.patch("/api/users/me", headers=headers,
                        json={"budget": "not-a-number"}).status_code == 422
    assert client.patch("/api/users/me", headers=headers,
                        json={"allergens": "peanut"}).status_code == 422
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": "D0007", "quantity": 0}).status_code == 422
    assert client.post("/api/auth/register", json={
        "email": "short@example.test", "password": "short"
    }).status_code == 422
