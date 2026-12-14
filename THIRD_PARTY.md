# Component and distribution notes

This inventory separates files in the source tree from software installed by the user or included by the macOS build. The [project MIT license](LICENSE) applies to the original software and documentation. It does not replace third-party notices or grant rights to independently owned assets.

| Component | Where it enters | Review before distribution |
| --- | --- | --- |
| Three.js | [Local script](web/three.min.js) | Keep the supplied [MIT notice](web/LICENSE-three.txt) with source and packaged copies. |
| Godot | The developer installs Godot separately. [build.command](build.command) copies the entire app into the bundle. | Review the [Godot distribution guidance](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html) and include the matching engine license and third-party notices for the exact build. |
| PySide6, Qt WebEngine and Qt PDF | Python environment and potentially the app bundle | Review [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) for the modules actually shipped, including Chromium components. |
| OpenCV, NumPy, SciPy, pyqtgraph | Installed from [Python requirements](requirements.txt) | Audit the actual package contents, including native libraries and color data. A dependency list alone cannot establish bundle contents. |
| pybind11, CMake, Ninja and PyInstaller | [Build tools](requirements-build.txt) and packaging | Review the native extension and any bundled runtime separately from the tools used to build it. |
| Logo, screenshots, shaders and geometry | Assets, docs and Godot scene | Confirm ownership and contributor permissions. Meshes and the noise texture can be reproduced from the local renderer sources. |

The [build specification](AquaSim%20Studio.spec) lists runtime data files. The Python environment, generated application and Godot executable are excluded from this source copy.

## Project provenance

The maintainer reports using generative AI to develop the project code and visual assets. The route comparison data comes from running the simulator on synthetic maps. Third-party software retains its own notices and license terms.
