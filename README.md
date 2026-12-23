# AquaSim Studio

[ Türkçe ](README.tr.md) · [First experiment](#first-experiment) · [Architecture](docs/architecture.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md)

Simulate a surface robot collecting floating waste on a 60 × 40 m lake. Drive it manually, follow GPS waypoints or try A* on the same map. Record a mission and replay it to see how currents, noisy measurements and obstacles change its path.

**Source version 1.5.3** · Intel macOS desktop · English and Turkish · Python 3.13 and C++20

Choose **English** or **Türkçe** under **Dil / Language** in the left sidebar. The app remembers this choice. You can change languages during a mission or replay. PDF reports use the selected language. The simulation, recordings and machine-readable export formats remain unchanged.

![AquaSim showing a conveyor between two hulls, live power readings and a speed plot](docs/studio.png)

*Godot conveyor camera in the 1.4.5 development build. The chart compares commanded and simulated speed.*

## Route planning and energy

| A* route on the lake | Power use during the same mission |
| --- | --- |
| ![Five synthetic targets and the start of the boat track in dark mode](docs/planning.png) | ![Power curve, battery and motor loads in light mode](docs/energy.png) |

*Version 1.5.2, rendered offscreen in Qt using the built-in example route. The 2D map runs without the 3D viewer in this test.*

## First experiment

Can the boat reach five targets in 120 simulated seconds? Each controller starts from the same position with the same seed, seven obstacles, 35 floating objects and a geometric sensor model. The desktop window stays closed.

![On seed 6 the GPS controller stops short of target five when time expires. A* reaches all five.](docs/routes.svg)

The white dots are targets in order. Target 5 is also the starting point. Grey circles show only fixed obstacles. Each grid square measures 10 m per side.

| Seed | Controller | Targets | Travel | Energy | Collisions |
| ---: | --- | ---: | ---: | ---: | ---: |
| 6 | GPS waypoints | 4/5 | 107.48 m | 1.41 Wh | 0 |
| 6 | A* | 5/5 | 108.01 m | 1.36 Wh | 0 |
| 42 | GPS waypoints | 5/5 | 105.64 m | 1.36 Wh | 0 |
| 42 | A* | 5/5 | 105.64 m | 1.36 Wh | 0 |

Seed 6 illustrates a difference in completion. Seed 42 shows a tie at this precision. These are two selected simulations. A general comparison would need more trials. Energy estimates use illustrative parameters without calibration against a physical boat.

**Try 20 paired maps.** GPS finished 14 of 20 missions and A* finished 16. Both missed the time limit on four maps. [Reproduce all 40 runs and inspect the failures](docs/route-sweep.md).

## Windows x64

Open a successful [Windows EXE run](https://github.com/furkan-ars/AquaSim-Studio-OSS/actions/workflows/windows.yml) and extract **AquaSimStudio-Windows-x64**. Launch `AquaSimStudio.exe`. The first launch unpacks Qt WebEngine and the C++ controller. This build uses the Qt desktop interface. Windows uses the default graphics adapter when Direct3D 11 hardware is available. If the device query fails, AquaSim selects the Direct3D WARP software renderer. Try `./AquaSimStudio.exe --warp` in PowerShell if the window opens in 2D. Software rendering can be slower. Explicit Chromium graphics settings take priority.

The Windows job requires A* progress and two distinct rendered 3D frames before publishing the EXE. **AquaSimStudio-test-results** contains the captured frames and the mission window.

## Run from source

On Intel macOS, install Python 3.13 and the Xcode Command Line Tools. Use Godot 4.8 in the Applications folder for the embedded 3D view. The command-line comparison needs no Godot process or connected hardware.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-build.txt
./native.command
.venv/bin/python -m tools.compare_routes --seed 6
.venv/bin/python -m tools.compare_routes --seed 42
```

To draw your own map, pass a new filename. The command refuses to overwrite an existing file.

```sh
mkdir -p local-data
.venv/bin/python -m tools.compare_routes --seed 6 --svg local-data/run-6.svg
```

## Drive and replay

Start the desktop with `.venv/bin/python main.py`.

1. Open **Rota planlama** (route planning), choose **A* rota**, then select **Görevi başlat** (start mission).
2. Press **E** to toggle the conveyor. **W A S D** takes manual control, **P** pauses and **F** restores the follow camera.
3. Use **Kaydet** to record, **Kaydı bitir** to finish and **Görev tekrarı** to replay. Change playback speed to inspect a turn.
4. In **Arıza testleri**, simulate sensor loss and inspect the resulting measurements. Compare runs with the same seed.

## What the model covers

The simulator integrates motion at 50 Hz. GPS, IMU, LiDAR and camera observations feed the navigation controller. The operator camera can orbit independently. The operator can also run a sweep, track waste or return to base. See the [data flow](docs/architecture.md), [model equations in Turkish](MODEL.md) and [test procedure](CONTRIBUTING.md).

Mission settings and recordings stay in the application data directory. Keep personal routes, exported reports and logs out of version control. Use synthetic cases for bug reports.

## Disclaimer

AquaSim Studio is intended for education, research and engineering development. **Independently validate results before using them in real systems. Never use the simulator as the sole basis for safety-critical decisions.**

The software is provided as is, without warranties of any kind. Simulation accuracy is not guaranteed. To the extent permitted by applicable law, the authors and copyright holders disclaim liability for data loss, financial or property loss, hardware damage and other consequences of use. Technical support, maintenance, updates and future development are not guaranteed.

[Full disclaimer](DISCLAIMER.md) · [Security reporting](SECURITY.md)

## License

The [MIT License](LICENSE) covers the original AquaSim Studio software and accompanying documentation. Third-party components retain their own terms, including the [Three.js MIT notice](web/LICENSE-three.txt). See [distribution notes](THIRD_PARTY.md).
