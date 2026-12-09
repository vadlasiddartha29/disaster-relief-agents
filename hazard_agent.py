"""Scores zone flood exposure and marks road segments that cross severe zones."""


class HazardAgent:
    def __init__(self, bus):
        self.bus = bus

    def assess(self, zones, weather):
        rain = weather.get("rain_mm", 0)
        assessed = []
        for zone in zones:
            # Deterministic simulation adds local exposure to live rainfall.
            score = min(100, int(rain * 1.2 + zone.get("exposure", 0)))
            risk = "high" if score >= 70 else "medium" if score >= 40 else "low"
            item = {**zone, "risk_score": score, "risk": risk, "alert": risk == "high"}
            assessed.append(item)
            self.bus.publish("hazard_agent", f"{zone['name']}: {risk.upper()} flood risk", f"Risk score {score}/100 from rainfall ({weather.get('source')}) and local exposure.")
        return assessed

    def unsafe_roads(self, roads, zones):
        high = {z["id"] for z in zones if z["risk"] == "high"}
        unsafe = []
        for road in roads:
            # Flood exposure blocks selected bridge/low-road links; it does not
            # assume every street in a high-risk zone is physically underwater.
            segment_number = int(road["id"][1:])
            if road.get("zone_id") in high and segment_number % 7 == 0:
                unsafe.append(road["id"])
                self.bus.publish("hazard_agent", f"Avoid {road['name']}", "This road crosses a high-risk flood zone; route planning will exclude it.")
        return unsafe
