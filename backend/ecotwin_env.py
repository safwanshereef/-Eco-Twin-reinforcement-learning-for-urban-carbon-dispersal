import os
import uuid
import numpy as np
import gymnasium as gym
from gymnasium import spaces
import sumo
import traci

HERE = os.path.dirname(os.path.abspath(__file__))
SUMO = os.path.join(sumo.SUMO_HOME, "bin", "sumo")
NET = os.path.join(HERE, "sumo_files", "grid.net.xml")
ROUTES = os.path.join(HERE, "sumo_files", "routes.rou.xml")


class EcoTwinEnv(gym.Env):
    END = 1800        # seconds per episode
    DELTA = 5         # seconds between decisions
    MIN_GREEN = 10

    def __init__(self):
        self.conn = None
        self._start(42)
        self.lights = [t for t in self.conn.trafficlight.getIDList()
                       if sum(self._is_green(p.state) for p in self._phases(t)) >= 2]
        self.lanes = {t: list(dict.fromkeys(self.conn.trafficlight.getControlledLanes(t)))
                      for t in self.lights}
        n = len(self.lights)
        # per junction: 0 = keep phase, 1 = switch
        self.action_space = spaces.MultiDiscrete([2] * n)
        # per junction: waiting vehicles, CO2 (g/s), phase index
        self.observation_space = spaces.Box(0, np.inf, (n * 3,), np.float32)

    def _start(self, seed):
        self.close()
        label = uuid.uuid4().hex
        traci.start([SUMO, "-n", NET, "-r", ROUTES, "--seed", str(seed),
                     "--no-step-log", "--no-warnings"], label=label)
        self.conn = traci.getConnection(label)
        self.total_co2_mg = 0.0

    def _phases(self, t):
        return self.conn.trafficlight.getAllProgramLogics(t)[0].phases

    @staticmethod
    def _is_green(state):
        return "g" in state.lower() and "y" not in state.lower()

    def _measure(self):
        waiting = np.array([sum(self.conn.lane.getLastStepHaltingNumber(l)
                                for l in self.lanes[t]) for t in self.lights], np.float32)
        co2 = np.array([sum(self.conn.lane.getCO2Emission(l)
                            for l in self.lanes[t]) / 1000 for t in self.lights], np.float32)
        return waiting, co2

    def _obs(self):
        waiting, co2 = self._measure()
        phase = [self.conn.trafficlight.getPhase(t) for t in self.lights]
        return np.concatenate([waiting, co2, phase]).astype(np.float32)

    def tick(self):
        self.conn.simulationStep()
        self.total_co2_mg += sum(self.conn.vehicle.getCO2Emission(v)
                                 for v in self.conn.vehicle.getIDList())

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self._start(42 if seed is None else seed)
        return self._obs(), {}

    def step(self, action):
        for t, a in zip(self.lights, action):
            phases = self._phases(t)
            current = self.conn.trafficlight.getPhase(t)
            if not self._is_green(phases[current].state):
                continue  # let yellow finish
            if a == 1 and self.conn.trafficlight.getSpentDuration(t) >= self.MIN_GREEN:
                self.conn.trafficlight.setPhase(t, (current + 1) % len(phases))
            else:
                self.conn.trafficlight.setPhaseDuration(t, 1000)

        waits, co2s = [], []
        for _ in range(self.DELTA):
            self.tick()
            w, c = self._measure()
            waits.append(w)
            co2s.append(c)
        wait, co2 = np.mean(waits, axis=0), np.mean(co2s, axis=0)

        # average waiting + average CO2 + worst CO2 hotspot
        reward = -float(wait.mean() / 10 + co2.mean() / 20 + co2.max() / 40)
        info = {"waiting": float(wait.sum()), "co2_g_s": float(co2.sum())}
        truncated = self.conn.simulation.getTime() >= self.END
        return self._obs(), reward, False, truncated, info

    @property
    def time(self):
        return self.conn.simulation.getTime()

    def snapshot(self):
        c = self.conn
        vehicles = []
        for v in c.vehicle.getIDList():
            x, y = c.vehicle.getPosition(v)
            vehicles.append({"id": v, "x": x, "y": y,
                             "angle": c.vehicle.getAngle(v), "speed": c.vehicle.getSpeed(v),
                             "co2": c.vehicle.getCO2Emission(v)})
        lights = [{"id": t, "pos": list(c.junction.getPosition(t)),
                   "state": c.trafficlight.getRedYellowGreenState(t)}
                  for t in self.lights]
        return {"time": self.time, "vehicles": vehicles, "lights": lights,
                "total_co2_kg": self.total_co2_mg / 1e6}

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None