import os
import uuid
import numpy as np
import gymnasium as gym
from gymnasium import spaces
import sumo
import traci

HERE = os.path.dirname(os.path.abspath(__file__))
SUMO = os.path.join(sumo.SUMO_HOME, 'bin', 'sumo')
NET = os.path.join(HERE, 'sumo_files', 'grid.net.xml')
ROUTES = os.path.join(HERE, 'sumo_files', 'routes.rou.xml')


class EcoTwinEnv(gym.Env):
    DELTA = 5         # seconds between decisions
    MIN_GREEN = 10

    def __init__(self, w_wait=0.10, w_co2=0.05, w_hot=0.025, episode_seconds=1800):
        super().__init__()
        self.w_wait, self.w_co2, self.w_hot = w_wait, w_co2, w_hot
        self.END = episode_seconds
        self.conn = None
        self._start(42)
        tls = self.conn.trafficlight
        self.phases = {t: tls.getAllProgramLogics(t)[0].phases for t in tls.getIDList()}
        self.lights = [t for t, ph in self.phases.items()
                       if sum(self._is_green(p.state) for p in ph) >= 2]
        self.lanes = {t: list(dict.fromkeys(tls.getControlledLanes(t))) for t in self.lights}
        n = len(self.lights)
        # per junction: 0 = keep phase, 1 = switch
        self.action_space = spaces.MultiDiscrete([2] * n)
        # per junction: waiting vehicles, CO2 (g/s), phase index (all scaled)
        self.observation_space = spaces.Box(0, np.inf, (n * 3,), np.float32)

    def _start(self, seed, scale=1.0):
        self.close()
        label = uuid.uuid4().hex
        traci.start([SUMO, '-n', NET, '-r', ROUTES, '--seed', str(seed),
                     '--scale', str(scale), '--no-step-log', '--no-warnings'], label=label)
        self.conn = traci.getConnection(label)
        self.total_co2_mg = 0.0

    @staticmethod
    def _is_green(state):
        return 'g' in state.lower() and 'y' not in state.lower()

    def _measure(self):
        lane = self.conn.lane
        wait = np.array([sum(lane.getLastStepHaltingNumber(l) for l in self.lanes[t])
                         for t in self.lights], np.float32)
        co2 = np.array([sum(lane.getCO2Emission(l) for l in self.lanes[t]) / 1000
                        for t in self.lights], np.float32)
        return wait, co2

    def _obs(self, wait, co2):
        phase = np.array([self.conn.trafficlight.getPhase(t) for t in self.lights], np.float32)
        return np.concatenate([wait / 10, co2 / 20, phase / 4]).astype(np.float32)

    def _advance(self):
        for _ in range(self.DELTA):
            self.conn.simulationStep()
        # emissions are sampled once per decision and scaled to DELTA seconds
        ids = self.conn.vehicle.getIDList()
        self.total_co2_mg += sum(self.conn.vehicle.getCO2Emission(v) for v in ids) * self.DELTA
        return self._measure()

    def _result(self, wait, co2):
        # waiting + average CO2 + worst CO2 hotspot
        reward = -float(self.w_wait * wait.mean() + self.w_co2 * co2.mean()
                        + self.w_hot * co2.max())
        info = {'waiting': float(wait.sum()), 'co2_g_s': float(co2.sum()),
                'co2_max': float(co2.max())}
        truncated = self.conn.simulation.getTime() >= self.END
        return self._obs(wait, co2), reward, False, truncated, info

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        run_seed = int(seed) if seed is not None else int(self.np_random.integers(1, 1_000_000))
        scale = 0.8 + 0.4 * ((run_seed * 37) % 100) / 100   # traffic volume varies per seed
        self._start(run_seed, scale)
        return self._obs(*self._measure()), {}

    def step(self, action):
        tls = self.conn.trafficlight
        for t, a in zip(self.lights, action):
            phases = self.phases[t]
            current = tls.getPhase(t)
            if not self._is_green(phases[current].state):
                continue  # let yellow finish
            if a == 1 and tls.getSpentDuration(t) >= self.MIN_GREEN:
                tls.setPhase(t, (current + 1) % len(phases))
            else:
                tls.setPhaseDuration(t, 1000)
        return self._result(*self._advance())

    def step_fixed(self):
        # SUMO's built-in fixed-time signals, used as the baseline
        return self._result(*self._advance())

    def tick(self):
        self.conn.simulationStep()
        self.total_co2_mg += sum(self.conn.vehicle.getCO2Emission(v)
                                 for v in self.conn.vehicle.getIDList())

    @property
    def time(self):
        return self.conn.simulation.getTime()

    def snapshot(self):
        c = self.conn
        vehicles = []
        for v in c.vehicle.getIDList():
            x, y = c.vehicle.getPosition(v)
            vehicles.append({'id': v, 'x': x, 'y': y, 'angle': c.vehicle.getAngle(v),
                             'speed': c.vehicle.getSpeed(v),
                             'co2': c.vehicle.getCO2Emission(v)})
        lights = [{'id': t, 'pos': list(c.junction.getPosition(t)),
                   'state': c.trafficlight.getRedYellowGreenState(t)}
                  for t in self.lights]
        return {'time': self.time, 'vehicles': vehicles, 'lights': lights,
                'total_co2_kg': self.total_co2_mg / 1e6}

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None