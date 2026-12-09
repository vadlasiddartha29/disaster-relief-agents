"""Coordinates shortages, supply, vehicles, dispatch approvals, and rerouting."""
import os
import uuid


def optional_ai_dispatch_note(state):
    """Use an Anthropic tool call when configured; deterministic planning remains the source of truth."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    try:
        from anthropic import Anthropic
        client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=8.0, max_retries=0)
        tool = {"name":"publish_dispatch_summary","description":"Return one short operational note for the dispatch decision log.","input_schema":{"type":"object","properties":{"summary":{"type":"string","description":"A concise, practical summary of the shortage response."}},"required":["summary"],"additionalProperties":False}}
        shelters = [{"name":s["name"],"needs":s["needs"],"stock":s["stock"]} for s in state["shelters"]]
        response = client.messages.create(model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"), max_tokens=120, tools=[tool], tool_choice={"type":"tool","name":"publish_dispatch_summary"}, messages=[{"role":"user","content":f"Summarize these shelter stock gaps in one sentence. Do not invent supplies or authorize dispatch: {shelters}"}])
        for block in response.content:
            if getattr(block,"type",None)=="tool_use" and isinstance(block.input,dict):
                return str(block.input.get("summary", ""))[:300]
    except Exception:
        # Bad credentials, an unavailable model, or a network outage must never stop the demo.
        return None
    return None


class Orchestrator:
    def __init__(self, bus, inventory, fleet, routes):
        self.bus, self.inventory, self.fleet, self.routes = bus, inventory, fleet, routes

    def reset(self):
        pass

    def complete_delivery(self, state, order):
        shelter = next(s for s in state["shelters"] if s["id"] == order["shelter_id"])
        vehicle = next(v for v in state["vehicles"] if v["id"] == order["vehicle_id"])
        self.inventory.deliver(shelter, order["item"], order["quantity"])
        order["status"] = "delivered"
        vehicle["status"] = "available"
        vehicle["route"] = []
        self.bus.publish("orchestrator", f"Delivered {order['quantity']} {order['item']} to {shelter['name']}", "Truck reached the shelter; stock was added to the shelter inventory and the vehicle returned to the available fleet.", "success")

    def create_relief_orders(self, state, graph):
        state["orders"] = []
        ai_note = optional_ai_dispatch_note(state)
        if ai_note:
            self.bus.publish("orchestrator", "Anthropic tool-call note", ai_note)
        for shelter in state["shelters"]:
            needs = self.inventory.shortages(shelter)
            for item, amount in needs.items():
                if amount <= 0:
                    continue
                quantity = min(amount, 30 if item == "water" else 20)
                self.bus.publish("inventory_agent", f"{shelter['name']} needs {amount} {item}", f"On hand: {shelter['stock'].get(item, 0)}; target: {shelter['needs'][item]}.", "alert")
                warehouse = self.inventory.find_supply(state, shelter, item, quantity)
                if not warehouse:
                    continue
                vehicle = self.fleet.select(state["vehicles"], warehouse, quantity)
                if not vehicle:
                    continue
                path, distance = self.routes.plan(graph, warehouse["node"], shelter["node"])
                if not path:
                    continue
                self.routes.announce(path, distance)
                self.inventory.reserve(warehouse, shelter, item, quantity)
                vehicle["status"] = "reserved"
                order = {"id": str(uuid.uuid4())[:8], "shelter_id": shelter["id"], "shelter": shelter["name"], "warehouse_id": warehouse["id"], "warehouse": warehouse["name"], "vehicle_id": vehicle["id"], "vehicle": vehicle["name"], "item": item, "quantity": quantity, "status": "awaiting_approval", "path": path, "distance_km": distance, "progress": 0, "rerouted": False}
                state["orders"].append(order)
                self.bus.publish("orchestrator", f"Dispatch proposal: {quantity} {item} → {shelter['name']}", f"Matched {warehouse['name']}, {vehicle['name']} and a {distance} km safe route. Awaiting human approval.", "order")
        if not state["orders"]:
            self.bus.publish("orchestrator", "No dispatch proposals created", "All shelter needs are met or supply, vehicle, or safe-route capacity is unavailable.", "warning")

    def set_order_decision(self, state, order_id, decision, graph):
        order = next((o for o in state["orders"] if o["id"] == order_id), None)
        if not order or order["status"] != "awaiting_approval":
            return order
        if decision == "approved":
            order["status"] = "en_route"
            order["progress"] = 0
            vehicle = next(v for v in state["vehicles"] if v["id"] == order["vehicle_id"])
            vehicle["status"] = "en_route"
            vehicle["route"] = order["path"]
            vehicle["node"] = order["path"][0]
            self.bus.publish("orchestrator", f"Dispatch approved: {order['id']}", "Human operator approved the proposed shipment; vehicle is now en route.", "success")
        else:
            order["status"] = "rejected"
            warehouse = next(w for w in state["warehouses"] if w["id"] == order["warehouse_id"])
            shelter = next(s for s in state["shelters"] if s["id"] == order["shelter_id"])
            self.inventory.release(warehouse, shelter, order["item"], order["quantity"])
            vehicle = next(v for v in state["vehicles"] if v["id"] == order["vehicle_id"])
            vehicle["status"] = "available"
            self.bus.publish("orchestrator", f"Dispatch rejected: {order['id']}", "Human operator rejected the proposal; inventory reservation and vehicle assignment were released.", "warning")
        return order

    def reroute_active_orders(self, state, graph, road_id):
        changed = 0
        for order in state["orders"]:
            if order["status"] != "en_route":
                continue
            current = order["path"][min(order["progress"], len(order["path"])-1)]
            target = order["path"][-1]
            path, distance = self.routes.plan(graph, current, target)
            if path:
                order["path"] = path
                order["progress"] = 0
                order["distance_km"] = distance
                order["rerouted"] = True
                vehicle = next(v for v in state["vehicles"] if v["id"] == order["vehicle_id"])
                vehicle["route"], vehicle["node"] = path, path[0]
                self.routes.announce(path, distance, f"Replanned after road {road_id} was blocked; path starts at current vehicle location.")
                self.bus.publish("orchestrator", f"New route set for {order['vehicle']}", f"{road_id} is closed, so the delivery now follows a different open route to {order['shelter']}.")
                changed += 1
            else:
                order["status"] = "delayed"
                self.bus.publish("orchestrator", f"Delivery {order['id']} delayed", "No safe detour is available; an operator should review the route.", "warning")
        return changed
