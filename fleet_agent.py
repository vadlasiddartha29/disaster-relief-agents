"""Chooses a vehicle that can carry the delivery and is closest to pickup."""


class FleetAgent:
    def __init__(self, bus):
        self.bus = bus

    def select(self, vehicles, warehouse, quantity):
        available = [v for v in vehicles if v["status"] == "available" and v["capacity"] >= quantity and v["fuel"] >= 20]
        available.sort(key=lambda v: ((v["lat"] - warehouse["lat"]) ** 2 + (v["lon"] - warehouse["lon"]) ** 2, -v["capacity"]))
        if not available:
            self.bus.publish("fleet_agent", "No vehicle is ready for this delivery", "Every truck is busy, short on fuel, or too small for this shipment. Next: free a truck, add a vehicle, or split the load.", "warning")
            return None
        vehicle = available[0]
        self.bus.publish("fleet_agent", f"{vehicle['name']} assigned", f"Capacity {vehicle['capacity']} units; {vehicle['fuel']}% fuel; nearest available vehicle able to carry this load.")
        return vehicle
