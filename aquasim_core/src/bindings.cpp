#include "aquasim/navigation.hpp"
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <stdexcept>

namespace py = pybind11;
using namespace aquasim;

namespace {
// Read a strict allowlist into owning C++ objects. No Python object or mutable
// dictionary survives a call. Truth metrics, object IDs and imagery are ignored.
template<typename T> T get(const py::dict& d, const char* key, T fallback) {
    if (!d.contains(key)) return fallback;
    auto value = d[key];
    if constexpr (std::is_same_v<T,bool>) {
        if (!py::isinstance<py::bool_>(value)) throw std::invalid_argument(key);
    } else if constexpr (std::is_arithmetic_v<T>) {
        if (py::isinstance<py::bool_>(value)) throw std::invalid_argument(key);
    }
    return py::cast<T>(value);
}

double number(const py::dict& d, const char* key) {
    if (!d.contains(key)) throw std::invalid_argument(key);
    return get(d,key,0.);
}

VehicleConfig config(VehicleConfig c, const py::dict& d) {
    c.speed = {get(d,"kp",c.speed.kp),get(d,"ki",c.speed.ki),get(d,"kd",c.speed.kd)};
    c.heading = {get(d,"hkp",c.heading.kp),get(d,"hki",c.heading.ki),get(d,"hkd",c.heading.kd)};
    c.target_speed = get(d,"target_speed",c.target_speed);
    c.lidar_range = get(d,"lidar_range",c.lidar_range);
    c.capacity = get(d,"capacity",c.capacity);
    c.belt_speed = get(d,"belt_speed",c.belt_speed);
    c.eco = get(d,"eco",c.eco);
    c.trash_count = get(d,"trash_count",c.trash_count);
    c.area = get(d,"area",c.area);
    c.home = get(d,"home",c.home);
    if (d.contains("model")) {
        const auto model = py::cast<std::string>(d["model"]);
        if (model != "dynamic" && model != "kinematic") throw std::invalid_argument("Invalid model");
        c.kinematic = model == "kinematic";
    }
    return c;
}

WorldModel chart(const py::sequence& rows) {
    if (rows.size() > 256) throw std::invalid_argument("Too many obstacles");
    WorldModel world;
    for (auto row : rows) {
        auto d = py::cast<py::dict>(row);
        if (get(d,"vx",0.) != 0 || get(d,"vy",0.) != 0)
            throw std::invalid_argument("Static chart required");
        world.chart.push_back({{number(d,"x"),number(d,"y")},number(d,"r")});
    }
    return world;
}

SensorFrame measurement(const py::dict& d) {
    SensorFrame s;
    s.t = get(d,"t",0.);
    s.estimate = {{number(d,"x"),number(d,"y")},number(d,"yaw"),number(d,"speed"),number(d,"omega")};
    auto& h = s.health;
    auto health = get(d,"health",py::dict{});
    for (const char* name : {"gps","imu","lidar","link"}) {
        const std::string key = std::string(name)+"_ok";
        if (!d.contains(key.c_str()) && !health.contains(key.c_str()) && !health.contains(name))
            throw std::invalid_argument("Missing critical health flag");
    }
    if (!d.contains("battery") && !health.contains("battery"))
        throw std::invalid_argument("Missing battery measurement");
    auto ok = [&](const char* name) {
        std::string key = std::string(name)+"_ok";
        return get(d,key.c_str(),true) && get(health,key.c_str(),true) && get(health,name,true);
    };
    h.gps = ok("gps");
    h.imu = ok("imu");
    h.lidar = ok("lidar");
    h.motor = ok("motor");
    h.link = ok("link");
    h.packet = ok("packet");
    h.camera = ok("camera");
    h.full = get(d,"full",false) || get(health,"full",false);
    h.jam = get(d,"jam",false) || get(health,"jam",false);
    h.battery = get(d,"battery",get(health,"battery",100.));
    h.kg = get(d,"kg",get(health,"kg",0.));
    h.count = get(d,"count",get(health,"count",0));
    if (d.contains("ranges")) {
        if (py::len(d["ranges"]) != 360) throw std::invalid_argument("Expected 360 ranges");
        s.ranges = py::cast<std::vector<double>>(d["ranges"]);
    } else {
        throw std::invalid_argument("Missing LiDAR data");
    }
    if (d.contains("detections")) {
        auto rows = py::cast<py::sequence>(d["detections"]);
        if (rows.size() > 512) throw std::invalid_argument("Too many detections");
        for (auto row : rows) {
            auto obj = py::cast<py::dict>(row);
            s.detections.push_back({number(obj,"x"),number(obj,"y")});
        }
    }
    return s;
}

ControlCommand command(const py::dict& d) {
    ControlCommand c;
    c.mode = get(d,"mode",c.mode);
    c.left = get(d,"left",0.);
    c.right = get(d,"right",0.);
    c.halt = get(d,"halt",false);
    c.belt = get(d,"belt",false);
    if (d.contains("faults")) {
        if (py::len(d["faults"]) > 32) throw std::invalid_argument("Too many faults");
        auto names = py::cast<std::vector<std::string>>(d["faults"]);
        c.faults.insert(names.begin(),names.end());
    }
    return c;
}

py::dict output(const MissionStatus& s) {
    using namespace pybind11::literals;
    return py::dict("left"_a=s.left, "right"_a=s.right, "belt"_a=s.belt,
                    "mode"_a=s.mode, "status"_a=s.status, "target"_a=s.target,
                    "route"_a=s.route, "total"_a=s.total, "reached"_a=s.reached,
                    "events"_a=s.events, "authority"_a=s.authority, "safety_reason"_a=s.safety_reason);
}

py::dict step(NavigationCore& core, const py::dict& sensor, const py::dict& cmd, double dt) {
    SensorFrame s;
    ControlCommand c;
    try {
        s = measurement(sensor);
        c = command(cmd);
    } catch (const py::cast_error&) {
        return output(core.reject());
    } catch (const py::error_already_set&) {
        return output(core.reject());
    } catch (const std::invalid_argument&) {
        return output(core.reject());
    }
    return output(core.step(s,c,dt));
}

template<class Fn> void validate(Fn fn) {
    try { fn(); }
    catch (const py::cast_error&) { throw py::value_error("Invalid input type or shape"); }
    catch (const py::error_already_set&) { throw py::value_error("Invalid data"); }
}
} // namespace

#ifdef __APPLE__
void bind_simulation_activity(py::module_& m);
#endif

PYBIND11_MODULE(aquasim_native, m) {
#ifdef __APPLE__
    bind_simulation_activity(m);
#endif
    m.doc() = "AquaSim SIL navigation and safety arbitration";
    m.attr("__version__") = "1.4.0";
    py::class_<NavigationCore>(m,"NavigationCore")
        .def(py::init<>())
        .def("configure",[](NavigationCore& core, const py::dict& cfg) {
            validate([&]{ core.configure(config(core.config(),cfg)); });
        },py::arg("cfg"))
        .def("update_world",[](NavigationCore& core, const py::sequence& rows) {
            validate([&]{ core.update_world(chart(rows)); });
        },py::arg("obstacles"))
        .def("set_mission",[](NavigationCore& core, const py::sequence& points) {
            if (points.size() > 4096) throw py::value_error("Too many waypoints");
            validate([&]{ core.set_mission({py::cast<Route>(points)}); });
        },py::arg("points"))
        .def("step",&step,py::arg("sensor"),py::arg("cmd"),py::arg("dt")=.02)
        .def("pause",&NavigationCore::pause)
        .def("resume",&NavigationCore::resume)
        .def("reset",&NavigationCore::reset);
}
