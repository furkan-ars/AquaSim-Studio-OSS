# One simulation step

The controller receives measurements and a map of known obstacles. The physics engine owns the true boat position. This separation lets the same navigation code operate on delayed measurements or on a replay of synthetic sensor data.

```mermaid
flowchart TD
  UI["PySide6 • mission and controls"] -->|commands| W["Worker • 50 Hz"]
  W --> S["Simulation.step"]
  S --> P["PhysicsWorld • motion, debris, energy"]
  P -->|world state| M["GPS, IMU, LiDAR, camera"]
  M -->|observations| C["NavigationCore • C++20"]
  S -->|mission and known map| C
  C -->|left and right thrust, conveyor| P
  S -->|20 Hz snapshots| D["Desktop dashboard"]
  D --> G["Godot or Three.js"]
  D -->|when recording| R["AsyncRecorder • SQLite"]
  R -->|replay| D
  CLI["Headless experiment"] --> S
```

1. [Simulation](../simulation.py) samples the current world through [Sensors](../sensors.py). An optional loopback transport models dropped or invalid packets.
2. [Navigator](../navigation.py) passes controller inputs through pybind11. The [C++ core](../aquasim_core/src/navigation.cpp) selects the next action.
3. The [world](../engine.py) integrates the action over 20 ms. [Worker](../worker.py) publishes snapshots and intermediate poses for manual driving. Drawing a frame does not advance time.
4. The operator camera changes the view. The sensor camera has its own pose. The [comparison tool](../tools/compare_routes.py) uses geometric observations, so it can run without rendering.
5. [Recordings](../recording.py) use an asynchronous SQLite writer. The headless comparison never opens the mission database.

**Türkçe.** Denetleyici, sensör ölçümlerini ve bilinen engelleri kullanır. Gerçek konum fizik motorunda kalır. Fizik adımı 20 ms, tam durum yayın hızı 20 Hz’dir. [Ayrıntılı mimari](../ARCHITECTURE.md) · [Model](../MODEL.md)
