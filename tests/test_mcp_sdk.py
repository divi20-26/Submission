import asyncio
import socket
import threading
import time

import httpx2
import pytest
import requests
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app import app


def _wait_for_server(server, thread, base_url):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if not thread.is_alive():
            raise RuntimeError("Uvicorn exited before the MCP test server became ready")
        if server.started:
            try:
                if requests.get(f"{base_url}/health", timeout=1).status_code == 200:
                    return
            except requests.RequestException:
                pass
        time.sleep(0.05)
    raise RuntimeError("Timed out waiting for the MCP test server")


def _issue_token(base_url):
    response = requests.get(f"{base_url}/api/eval/token", timeout=5)
    response.raise_for_status()
    return response.json()["token"]


def _open_mcp_client(base_url, token):
    http_client = httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx2.Timeout(30.0, read=300.0),
    )
    transport = streamable_http_client(f"{base_url}/mcp", http_client=http_client)
    return http_client, Client(transport)


def test_official_mcp_client_discovers_schemas_and_rejects_invalid_auth(mcp_base_url):
    assert requests.get(f"{mcp_base_url}/mcp", timeout=5).status_code == 401
    assert requests.get(
        f"{mcp_base_url}/mcp",
        headers={"Authorization": "Bearer invalid"},
        timeout=5,
    ).status_code == 401

    token = _issue_token(mcp_base_url)

    async def verify_client():
        http_client, client = _open_mcp_client(mcp_base_url, token)
        async with http_client:
            async with client:
                assert client.server_info.name == "Twiggy Genie"
                assert client.protocol_version
                assert client.server_capabilities.tools is not None
                tools = await client.list_tools()

                by_name = {tool.name: tool for tool in tools.tools}
                assert set(by_name) == {
                    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
                    "preview_order", "place_order", "get_order", "track_order",
                    "cancel_order",
                }
                assert by_name["get_menu"].input_schema["required"] == ["restaurant_id"]
                assert by_name["add_to_cart"].input_schema["required"] == ["dish_id"]
                assert by_name["search_restaurants"].output_schema["properties"][
                    "result"
                ]["type"] == "array"
                assert by_name["get_menu"].output_schema["required"] == [
                    "restaurant", "dishes"
                ]
                assert all(tool.input_schema["type"] == "object" for tool in tools.tools)
                assert all(tool.output_schema for tool in tools.tools)

                invalid = await client.call_tool("get_menu", {})
                assert invalid.is_error

    asyncio.run(verify_client())


def test_official_mcp_client_executes_user_isolated_ordering_flow(mcp_base_url):
    first_token = _issue_token(mcp_base_url)
    second_token = _issue_token(mcp_base_url)
    first_headers = {"Authorization": f"Bearer {first_token}"}
    updated = requests.patch(
        f"{mcp_base_url}/api/users/me",
        headers=first_headers,
        json={"address": "MCP test delivery address"},
        timeout=5,
    )
    assert updated.status_code == 200

    async def verify_ordering():
        first_http, first_client = _open_mcp_client(mcp_base_url, first_token)
        second_http, second_client = _open_mcp_client(mcp_base_url, second_token)
        async with first_http, second_http:
            async with first_client, second_client:
                restaurants_result = await first_client.call_tool(
                    "search_restaurants",
                    {
                        "city": "Bengaluru",
                        "diet": "vegetarian",
                        "is_open": True,
                        "limit": 1,
                    },
                )
                assert not restaurants_result.is_error
                restaurant = restaurants_result.structured_content["result"][0]
                assert restaurant["is_open"] is True

                menu_result = await first_client.call_tool(
                    "get_menu",
                    {"restaurant_id": restaurant["id"], "veg_only": True},
                )
                assert not menu_result.is_error
                dish = menu_result.structured_content["dishes"][0]
                assert dish["veg_type"] == "veg"

                cart_result = await first_client.call_tool(
                    "add_to_cart", {"dish_id": dish["id"]}
                )
                assert not cart_result.is_error
                assert cart_result.structured_content["items"][0]["dish_id"] == dish["id"]

                second_cart = await second_client.call_tool("view_cart")
                assert not second_cart.is_error
                assert second_cart.structured_content["items"] == []
                assert (await first_client.call_tool("view_cart")).structured_content["items"]

                preview = await first_client.call_tool("preview_order")
                assert not preview.is_error
                confirmation = preview.structured_content["confirmation_id"]
                assert preview.structured_content["requires_explicit_approval"] is True

                placed = await first_client.call_tool(
                    "place_order", {"confirmation_id": confirmation}
                )
                assert not placed.is_error
                order_id = placed.structured_content["id"]

                fetched = await first_client.call_tool("get_order", {"order_id": order_id})
                assert not fetched.is_error
                assert fetched.structured_content["items"]
                assert (await first_client.call_tool(
                    "track_order", {"order_id": order_id}
                )).structured_content["order_id"] == order_id

                cancelled = await first_client.call_tool(
                    "cancel_order", {"order_id": order_id}
                )
                assert not cancelled.is_error
                assert cancelled.structured_content["status"] == "cancelled"
                duplicate = await first_client.call_tool(
                    "place_order", {"confirmation_id": confirmation}
                )
                assert duplicate.is_error

                unauthorized_order = await second_client.call_tool(
                    "get_order", {"order_id": order_id}
                )
                assert unauthorized_order.is_error

    asyncio.run(verify_ordering())


@pytest.fixture(scope="module")
def mcp_base_url():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        _wait_for_server(server, thread, base_url)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            raise RuntimeError("MCP test server did not stop cleanly")
