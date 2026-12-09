"""Plans shortest safe road paths and recomputes them after road changes."""
import networkx as nx


class RouteAgent:
    def __init__(self, bus):
        self.bus = bus

    def plan(self, graph, start, destination):
        safe = nx.Graph()
        safe.add_nodes_from(graph.nodes(data=True))
        for a, b, data in graph.edges(data=True):
            if not data.get("unsafe") and not data.get("blocked"):
                safe.add_edge(a, b, **data)
        try:
            path = nx.shortest_path(safe, start, destination, weight="distance_km")
            distance = sum(safe[a][b]["distance_km"] for a, b in zip(path, path[1:]))
            return path, round(distance, 1)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            self.bus.publish("route_agent", "No safe route found", f"No open path connects {start} to {destination}.", "warning")
            return [], 0

    def announce(self, path, distance, reason="Shortest safe path avoids unsafe and blocked roads."):
        if path:
            self.bus.publish("route_agent", f"Safe route planned · {distance} km", f"{reason} Route: {' → '.join(path)}.")
