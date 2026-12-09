"""Fictional Riverside District seed: 25 connected map nodes, 3 depots, 5 shelters."""
import networkx as nx


def build_seed_state():
    # Hyderabad-like coordinates keep the OpenStreetMap view familiar; locations are fictional.
    centers = {
        "N01": (17.395, 78.475), "N02": (17.395, 78.485), "N03": (17.395, 78.495), "N04": (17.395, 78.505), "N05": (17.395, 78.515),
        "N06": (17.385, 78.475), "N07": (17.385, 78.485), "N08": (17.385, 78.495), "N09": (17.385, 78.505), "N10": (17.385, 78.515),
        "N11": (17.375, 78.475), "N12": (17.375, 78.485), "N13": (17.375, 78.495), "N14": (17.375, 78.505), "N15": (17.375, 78.515),
        "N16": (17.365, 78.475), "N17": (17.365, 78.485), "N18": (17.365, 78.495), "N19": (17.365, 78.505), "N20": (17.365, 78.515),
        "N21": (17.355, 78.475), "N22": (17.355, 78.485), "N23": (17.355, 78.495), "N24": (17.355, 78.505), "N25": (17.355, 78.515),
    }
    zones = [
        {"id": "z-north", "name": "North Bank", "nodes": ["N01", "N02", "N03", "N04", "N05"], "bounds": [[17.400, 78.469], [17.400, 78.521], [17.390, 78.521], [17.390, 78.469]], "exposure": 5},
        {"id": "z-central", "name": "Central Ward", "nodes": ["N06", "N07", "N08", "N09", "N10", "N11", "N12", "N13", "N14", "N15"], "bounds": [[17.390, 78.469], [17.390, 78.521], [17.370, 78.521], [17.370, 78.469]], "exposure": 28},
        {"id": "z-south", "name": "South Lowlands", "nodes": ["N16", "N17", "N18", "N19", "N20", "N21", "N22", "N23", "N24", "N25"], "bounds": [[17.370, 78.469], [17.370, 78.521], [17.350, 78.521], [17.350, 78.469]], "exposure": 55},
    ]
    roads, graph = [], nx.Graph()
    for node, (lat, lon) in centers.items(): graph.add_node(node, lat=lat, lon=lon)
    def add_edge(a, b, name):
        za = next(z["id"] for z in zones if a in z["nodes"])
        road = {"id": f"R{len(roads)+1:02d}", "name": name, "from": a, "to": b, "zone_id": za, "blocked": False, "unsafe": False}
        roads.append(road); graph.add_edge(a, b, distance_km=1.2, blocked=False, unsafe=False, road_id=road["id"])
    # A 5x5 grid (40 edges) plus five cross-links is connected and detour-capable.
    for row in range(5):
        for col in range(5):
            node = f"N{row*5+col+1:02d}"
            if col < 4: add_edge(node, f"N{row*5+col+2:02d}", f"Grid {row+1} · East")
            if row < 4: add_edge(node, f"N{(row+1)*5+col+1:02d}", f"Grid {col+1} · South")
    for a,b in [("N01","N07"),("N05","N09"),("N11","N17"),("N15","N19"),("N21","N25")]: add_edge(a,b,"Relief connector")
    warehouses = [
        {"id":"w1","name":"North Relief Depot","node":"N02","lat":centers["N02"][0],"lon":centers["N02"][1],"stock":{"water":160,"food":120,"medicine":55}},
        {"id":"w2","name":"Central Supply Hub","node":"N13","lat":centers["N13"][0],"lon":centers["N13"][1],"stock":{"water":220,"food":170,"medicine":90}},
        {"id":"w3","name":"South Logistics Yard","node":"N24","lat":centers["N24"][0],"lon":centers["N24"][1],"stock":{"water":130,"food":145,"medicine":65}},
    ]
    shelters = []
    for i,(name,node,stocks) in enumerate([("Riverside School","N04",{"water":8,"food":12,"medicine":5}), ("East Community Hall","N10",{"water":15,"food":8,"medicine":4}), ("Market Shelter","N14",{"water":10,"food":7,"medicine":3}), ("South Clinic","N20",{"water":18,"food":10,"medicine":5}), ("Hilltop School","N22",{"water":12,"food":9,"medicine":7})],1):
        shelters.append({"id":f"s{i}","name":name,"node":node,"lat":centers[node][0],"lon":centers[node][1],"stock":stocks,"needs":{"water":65,"food":48,"medicine":20}})
    vehicles=[]
    for i,(node,cap,fuel) in enumerate([("N01",55,88),("N06",70,75),("N12",45,92),("N17",65,81),("N21",60,68),("N25",80,95)],1):
        vehicles.append({"id":f"v{i}","name":f"Relief Truck {i}","node":node,"lat":centers[node][0],"lon":centers[node][1],"capacity":cap,"fuel":fuel,"status":"available","route":[]})
    state={"nodes":[{"id":n,"lat":p[0],"lon":p[1]} for n,p in centers.items()],"zones":zones,"shelters":shelters,"warehouses":warehouses,"vehicles":vehicles,"roads":roads,"orders":[],"weather":{"rain_mm":0,"source":"Waiting for flood trigger"},"weather_mode":"waiting"}
    return state, graph


if __name__ == "__main__":
    seeded, network = build_seed_state()
    print("Riverside District demo seed ready")
    for label, key in (("nodes", "nodes"), ("roads", "roads"), ("warehouses", "warehouses"), ("shelters", "shelters"), ("vehicles", "vehicles")):
        print(f"  {label}: {len(seeded[key])}")
