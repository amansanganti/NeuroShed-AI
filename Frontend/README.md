# NeuroSched AI

Intent-aware system optimizer that detects what you are doing, applies OS-level scheduling changes, measures whether they helped, and visualizes the result in a live Flask dashboard.

## Problem Statement

Modern laptops often waste CPU and memory on background apps while the user is gaming, coding, streaming, or attending meetings. Manual cleanup is slow, inconsistent, and easy to forget.

NeuroSched AI solves that by:

- detecting the current workload intent
- prioritizing important apps
- throttling or suspending low-value background work when supported
- measuring before/after performance so the optimizer can adapt

## Features

- Hybrid intent detection: rule-based scoring + lightweight ML classification + time-of-day priors
- Optional window/tab activity hints via `pygetwindow` for apps like YouTube, Netflix, IDEs, and meeting tools
- Config-driven scheduler rules from [config/scheduler_rules.json](/Users/amansanganti/Desktop/NeuroSched%20AI/config/scheduler_rules.json)
- Lightweight app intent priorities from [config.json](/Users/amansanganti/Desktop/NeuroSched%20AI/config.json)
- Real process priority changes on macOS, Linux, and Windows when permissions allow
- Linux cgroup CPU/RAM controls for stronger background throttling
- Zero-Lag mode for suspend/resume of selected background processes on macOS/Linux
- Feedback loop that compares before/after snapshots and adjusts throttle aggression
- Live Flask dashboard showing intents, running apps, verification, and utilization trends
- Workload priority planner to override auto-detected intent with your own order
- Local-only operation with no cloud dependency

## Architecture

```text
SystemMonitor
  -> collects CPU, RAM, GPU, active window, process list, history

IntentDetector
  -> rule engine + ML bootstrap classifier + time priors

ResourceScheduler
  -> config-driven priority rules + cgroup controls + zero-lag suspend

NeuroSchedService
  -> optimize cycle + feedback loop + adaptive aggression

Flask Dashboard
  -> live UI for apps, verification, trends, controls, and workload plans
```

## Project Layout

```text
NeuroSched AI/
├── backend.py
├── app_config.py
├── config.json
├── dashboard.py
├── main.py
├── ml_feedback.py
├── ml_intent.py
├── monitor.py
├── window_activity.py
├── intent_detector.py
├── scheduler.py
├── logger.py
├── feedback_history.json
├── config/
│   └── scheduler_rules.json
├── test_intent_detector.py
├── test_feedback_persistence.py
├── test_scheduler.py
├── neurosched_live_tab_detection.html
└── requirements.txt
```

## How It Works

### 1. Monitoring

The monitor captures:

- total CPU usage
- per-core CPU usage
- RAM usage
- GPU usage where supported
- active window
- per-process CPU and memory
- recent utilization history for the dashboard graph

### 2. Intent Detection

The detector combines:

- app and window-title heuristics
- optional multi-window title scanning through `pygetwindow`
- CPU-aware scoring
- a lightweight scikit-learn classifier in `ml_intent.py` trained from built-in seed examples
- detector-side fusion of ML probabilities with process and window-title hints

### 3. Scheduling

Rules come from [config/scheduler_rules.json](/Users/amansanganti/Desktop/NeuroSched%20AI/config/scheduler_rules.json), not hardcoded constants, so the policy can be changed without editing Python source.

### 4. Feedback Loop

Each live optimization cycle:

1. captures a pre-change snapshot
2. applies scheduling
3. captures a post-change snapshot
4. compares CPU and focus-load deltas
5. predicts the next aggression level with a lightweight ML helper and blends that with measured feedback
6. saves recent feedback history to `feedback_history.json`

## Dashboard

The built-in Flask dashboard already provides:

- detected intent and confidence
- grouped running apps
- verification of applied vs dry-run changes
- workload planner
- control center
- CPU / RAM / GPU / temperature trend graph

Run the backend and open `http://127.0.0.1:5050`.

## Installation

```bash
pip install -r requirements.txt
```

If you want richer window-title scanning for browser/media detection, make sure `pygetwindow` installs successfully on your platform.

Windows priority control also needs:

```bash
pip install pywin32
```

## Running

### Terminal Mode

Dry run:

```bash
python3 main.py --dry-run --dashboard
```

Live mode:

```bash
sudo python3 main.py --dashboard
```

### Dashboard Mode

```bash
python3 backend.py
```

Or with elevated privileges:

```bash
sudo python3 backend.py
```

You can also use:

```bash
./start.sh
```

## Testing

```bash
python3 -m unittest test_scheduler.py test_intent_detector.py
```

## Platform Notes

- macOS: live priority lowering and suspend/resume can work for controllable processes; raising priority generally needs sudo
- Linux: strongest support, including cgroup CPU and RAM limits
- Windows: requires `pywin32` for priority classes

## Screenshots

Suggested screenshots for GitHub and viva:

- dashboard home with intent bars and verification
- app priority table during Coding mode
- utilization trend graph during Gaming or Streaming mode
- workload priority planner in action

## WOW Feature

Adaptive Focus Mode is now the standout demo feature:

- detects workload intent
- optimizes background apps
- checks whether system load improved
- auto-adjusts future throttle strength

That gives the project a stronger “closed-loop intelligent systems” story for placements and viva presentations.

## Privacy

- fully local
- no internet required for core functionality
- no access to personal file contents
- only process metadata, usage metrics, and active window name are read

## Troubleshooting

- If boosts fail but lowering priority works, run with `sudo` or Administrator privileges
- If active-window detection fails on Linux, install `xdotool`
- If Windows priority changes fail, install `pywin32`
- If Linux cgroups fail, verify your system uses writable cgroup v1 or v2 mounts
