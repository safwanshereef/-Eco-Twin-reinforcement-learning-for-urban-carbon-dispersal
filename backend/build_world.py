import os, sys, json, subprocess
import sumo, sumolib

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
os.makedirs("sumo_files", exist_ok=True)
os.makedirs("output", exist_ok=True)

BIN = os.path.join(sumo.SUMO_HOME, "bin")
NET = "sumo_files/grid.net.xml"
ROUTES = "sumo_files/routes.rou.xml"
N = 5  # junctions per side

subprocess.run([os.path.join(BIN, "netgenerate"), "--grid", f"--grid.number={N}",
    "--grid.length=200", "--grid.attach-length=200", "--default.lanenumber=2",
    "--default-junction-type=traffic_light", "-o", NET], check=True)

subprocess.run([sys.executable, os.path.join(sumo.SUMO_HOME, "tools", "randomTrips.py"),
    "-n", NET, "-o", "sumo_files/trips.xml", "-r", ROUTES, "-e", "1800", "-p", "0.8",
    "--fringe-factor", "5", "--seed", "42", "--validate"],
    check=True, env=dict(os.environ, SUMO_HOME=sumo.SUMO_HOME))

net = sumolib.net.readNet(NET)
data = {"roads": [[list(p[:2]) for p in e.getShape()] for e in net.getEdges()],
        "lights": [{"id": n.getID(), "pos": list(n.getCoord()[:2])}
                   for n in net.getNodes() if n.getType() == "traffic_light"]}
with open("../frontend/public/grid.json", "w") as f:
    json.dump(data, f)
print("World ready:", len(data["roads"]), "roads")