"""
Tests for restocking API endpoints.
"""
import pytest
from datetime import datetime


class TestRestockingEndpoints:
    """Test suite for restocking-related endpoints."""

    # ---- GET /api/restocking/recommendations ----

    def test_get_recommendations_structure(self, client):
        """Test the recommendation response has the expected shape."""
        response = client.get("/api/restocking/recommendations?budget=5000")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, dict)
        assert "budget" in data
        assert "total_cost" in data
        assert "remaining_budget" in data
        assert "items" in data
        assert isinstance(data["items"], list)

        for item in data["items"]:
            assert "item_sku" in item
            assert "item_name" in item
            assert "trend" in item
            assert "unit_cost" in item
            assert "recommended_quantity" in item
            assert "line_total" in item
            # Only items actually worth buying should ever be returned
            assert item["recommended_quantity"] > 0

    def test_recommendations_total_cost_matches_line_items(self, client):
        """Test that total_cost equals the sum of each item's line_total."""
        response = client.get("/api/restocking/recommendations?budget=5000")
        data = response.json()

        calculated_total = sum(item["line_total"] for item in data["items"])
        assert abs(data["total_cost"] - calculated_total) < 0.01

    def test_recommendations_never_exceed_budget(self, client):
        """Test that the allocation never spends more than the given budget."""
        response = client.get("/api/restocking/recommendations?budget=5000")
        data = response.json()

        assert data["total_cost"] <= data["budget"]
        assert abs(data["remaining_budget"] - (data["budget"] - data["total_cost"])) < 0.01

    def test_recommendations_prioritize_increasing_trend(self, client):
        """Test that, given a large budget, the top recommendation has increasing demand."""
        response = client.get("/api/restocking/recommendations?budget=100000")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) > 0
        assert data["items"][0]["trend"] == "increasing"

    def test_recommendations_budget_zero(self, client):
        """Test that a zero budget recommends nothing."""
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["remaining_budget"] == 0

    def test_recommendations_budget_below_cheapest_item(self, client):
        """Test that a budget too small to afford any item recommends nothing."""
        response = client.get("/api/restocking/recommendations?budget=1")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["remaining_budget"] == data["budget"]

    def test_recommendations_negative_budget_rejected(self, client):
        """Test that a negative budget is rejected with a validation error."""
        response = client.get("/api/restocking/recommendations?budget=-10")
        assert response.status_code == 422

    def test_recommendations_requires_budget_param(self, client):
        """Test that omitting the required budget query param is rejected."""
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 422

    # ---- POST /api/restocking/orders ----

    def test_create_restock_order_success(self, client):
        """Test submitting a restock order with a workable budget."""
        response = client.post("/api/restocking/orders", json={"budget": 5000})
        assert response.status_code == 201

        data = response.json()
        assert "id" in data
        assert data["lead_time_days"] == 7
        assert data["status"] == "Submitted"
        assert isinstance(data["items"], list)
        assert len(data["items"]) > 0

        for item in data["items"]:
            assert "item_sku" in item
            assert "quantity" in item
            assert "unit_cost" in item
            assert "line_total" in item
            assert item["quantity"] > 0

    def test_create_restock_order_appears_in_submitted_orders(self, client):
        """Test that a submitted order is retrievable afterward."""
        create_response = client.post("/api/restocking/orders", json={"budget": 5000})
        created_order = create_response.json()

        list_response = client.get("/api/restocking/orders")
        assert list_response.status_code == 200

        all_orders = list_response.json()
        order_ids = [order["id"] for order in all_orders]
        assert created_order["id"] in order_ids

    def test_expected_delivery_is_seven_days_after_created(self, client):
        """Test the fixed 7-day lead time is reflected in the actual dates."""
        response = client.post("/api/restocking/orders", json={"budget": 5000})
        data = response.json()

        created = datetime.fromisoformat(data["created_date"])
        expected_delivery = datetime.fromisoformat(data["expected_delivery_date"])

        assert (expected_delivery - created).days == 7

    def test_create_restock_order_budget_too_low(self, client):
        """Test that a budget too small to afford any item is rejected."""
        response = client.post("/api/restocking/orders", json={"budget": 1})
        assert response.status_code == 400

        data = response.json()
        assert "detail" in data

    def test_create_restock_order_zero_budget_rejected(self, client):
        """Test that a zero budget is rejected (valid type, invalid business value)."""
        response = client.post("/api/restocking/orders", json={"budget": 0})
        assert response.status_code == 400

        data = response.json()
        assert "detail" in data

    def test_create_restock_order_negative_budget_rejected(self, client):
        """Test that a negative budget is rejected."""
        response = client.post("/api/restocking/orders", json={"budget": -10})
        assert response.status_code == 400

    def test_create_restock_order_missing_budget(self, client):
        """Test that a missing budget field is a validation error."""
        response = client.post("/api/restocking/orders", json={})
        assert response.status_code == 422

    # ---- Regression guard ----

    def test_backlog_endpoint_unaffected_by_restock_orders(self, client):
        """Test that submitting restock orders never breaks /api/backlog.

        get_backlog() indexes purchase_orders entries with po["backlog_item_id"]
        directly (no .get()) - if a restock order were ever appended into that
        same list without that key, this would raise a KeyError.
        """
        client.post("/api/restocking/orders", json={"budget": 5000})

        response = client.get("/api/backlog")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_demand_endpoint_includes_new_cost_fields(self, client):
        """Test that /api/demand now exposes unit_cost/category/warehouse per item."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for item in data:
            assert "unit_cost" in item
            assert isinstance(item["unit_cost"], (int, float))
            assert item["unit_cost"] > 0
