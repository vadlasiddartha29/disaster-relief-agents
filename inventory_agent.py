"""Finds supply, reserves stock, and flags shelter shortages."""


class InventoryAgent:
    def __init__(self, bus):
        self.bus = bus

    def shortages(self, shelter):
        return {item: max(0, shelter["needs"].get(item, 0) - shelter["stock"].get(item, 0)) for item in ("water", "food", "medicine")}

    def find_supply(self, state, shelter, item, quantity):
        candidates = [w for w in state["warehouses"] if w["stock"].get(item, 0) >= quantity]
        candidates.sort(key=lambda w: ((w["lat"] - shelter["lat"]) ** 2 + (w["lon"] - shelter["lon"]) ** 2, w["id"]))
        if candidates:
            source = candidates[0]
            self.bus.publish("inventory_agent", f"Supply found: {quantity} {item} from {source['name']}", f"Nearest warehouse with sufficient unreserved stock; {source['stock'][item]} units available.")
            return source
        self.bus.publish("inventory_agent", f"Shortage unresolved: {item}", f"No warehouse has {quantity} available units.", "warning")
        return None

    def reserve(self, warehouse, shelter, item, quantity):
        warehouse["stock"][item] -= quantity

    def release(self, warehouse, shelter, item, quantity):
        warehouse["stock"][item] += quantity

    def deliver(self, shelter, item, quantity):
        shelter["stock"][item] = shelter["stock"].get(item, 0) + quantity
