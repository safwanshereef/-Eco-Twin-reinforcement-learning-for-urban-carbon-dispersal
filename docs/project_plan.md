# Project Plan

## Problem

Traffic light optimisation normally minimises vehicle waiting time and ignores the environmental cost of stop and go traffic, which builds up CO2 and smog at major intersections.

## Objective

Train a multi-objective Reinforcement Learning agent that controls the traffic lights of a simulated city grid to reduce both waiting time and carbon concentration, and show it on a live map dashboard.

## Plan

| Week | Backend | Frontend |
|---|---|---|
| 1 | SUMO setup, mock city grid, realistic traffic demand, baseline | React app, Deck.gl map, base city grid view |
| 2 | Gym environment, reward for waiting and CO2 | WebSocket live render of moving vehicles |
| 3 | Train the agent (PPO), tune the balance | Carbon heatmap overlay |
| 4 | Final pipeline: trained model controls live lights | Live charts of total CO2 and average wait |

## Deliverables

Source code, project documentation, project report, presentation, model evaluation results and a final demonstration.

## Notes

- The RL library is Stable-Baselines3 (PPO), which works on Windows. Ray RLlib has limited Windows support.
- The city is a mock grid, not a real road map.
