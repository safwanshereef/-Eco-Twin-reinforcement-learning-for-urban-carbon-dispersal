import argparse
import os
import time
import numpy as np
from stable_baselines3 import PPO
from ecotwin_env import EcoTwinEnv

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, 'models')
EVAL_SEEDS = [101, 102]
EPISODE_SECONDS = 900


def run_episode(env, seed, policy=None):
    # policy=None runs SUMO's built-in fixed-time signals
    obs, _ = env.reset(seed=seed)
    waiting, steps = 0.0, 0
    while True:
        if policy is None:
            obs, reward, terminated, truncated, info = env.step_fixed()
        else:
            action, _ = policy.predict(obs, deterministic=True)
            obs, reward, terminated, truncated, info = env.step(action)
        waiting += info['waiting']
        steps += 1
        if truncated:
            break
    return {'co2_kg': env.total_co2_mg / 1e6, 'avg_waiting': waiting / steps}


def evaluate(policy, label):
    env = EcoTwinEnv(episode_seconds=EPISODE_SECONDS)
    runs = [run_episode(env, s, policy) for s in EVAL_SEEDS]
    env.close()
    return {'name': label,
            'co2_kg': float(np.mean([r['co2_kg'] for r in runs])),
            'avg_waiting': float(np.mean([r['avg_waiting'] for r in runs]))}


def train(name, w_wait, w_co2, w_hot, timesteps):
    os.makedirs(MODELS, exist_ok=True)
    env = EcoTwinEnv(w_wait, w_co2, w_hot, EPISODE_SECONDS)
    model = PPO('MlpPolicy', env, n_steps=180, batch_size=60, learning_rate=3e-4,
                gamma=0.99, ent_coef=0.01, seed=0, verbose=0)
    start = time.time()
    model.learn(total_timesteps=timesteps)
    env.close()
    model.save(os.path.join(MODELS, 'ppo_' + name))
    print(name, 'trained for', timesteps, 'steps in', round((time.time() - start) / 60, 1), 'min')
    return model


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--name', default='balanced')
    p.add_argument('--w-wait', type=float, default=0.10)
    p.add_argument('--w-co2', type=float, default=0.05)
    p.add_argument('--w-hot', type=float, default=0.025)
    p.add_argument('--timesteps', type=int, default=10800)
    a = p.parse_args()
    trained = train(a.name, a.w_wait, a.w_co2, a.w_hot, a.timesteps)
    print(evaluate(None, 'fixed_time'))
    print(evaluate(trained, a.name))