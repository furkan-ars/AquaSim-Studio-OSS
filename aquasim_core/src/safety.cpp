#include "aquasim/navigation.hpp"
#include <algorithm>
#include <cmath>
#include <map>

namespace aquasim {
namespace {
const std::map<std::string,std::string> messages{
    {"gps","GPS sinyal kaybı"}, {"lidar","LiDAR arızası"}, {"motor","Motor arızası"},
    {"battery","Düşük batarya"}, {"jam","Konveyör sıkıştı"}, {"link","Bağlantı kesildi"},
    {"imu","Geçersiz IMU ölçümü"}, {"packet","Bozuk paket reddedildi"},
    {"camera","Kamera verisi yok"}, {"depleted","Enerji tükendi"},
    {"full","Hazne dolu"}, {"home_unavailable","Dönüş noktası tanımlı değil"},
    {"invalid","Geçersiz kontrol verisi"}, {"halt","Acil durdurma"}
};

bool valid_frame(const SensorFrame& s, const ControlCommand& cmd) {
    const auto& e = s.estimate;
    const auto& h = s.health;
    const auto modes = {"manual", "waypoint", "lawn", "astar", "home", "waste"};
    if (std::find(modes.begin(),modes.end(),cmd.mode) == modes.end()) return false;
    for (const auto& fault : cmd.faults) if (!messages.contains(fault)) return false;
    for (double value : {s.t,e.speed,e.omega,e.yaw,e.position[0],e.position[1],
                         h.kg,h.battery,cmd.left,cmd.right})
        if (!std::isfinite(value)) return false;
    if (s.t < 0 || h.battery < 0 || h.battery > 100 || h.kg < 0 || h.count < 0 ||
        std::abs(e.position[0]) > 100 || std::abs(e.position[1]) > 100 ||
        std::abs(e.speed) > 100 || std::abs(e.omega) > 100 || std::abs(e.yaw) > 1000 ||
        s.ranges.size() != 360 || s.detections.size() > 512)
        return false;
    for (double r : s.ranges) if (!(r >= 0 && r <= 100)) return false;
    for (Point p : s.detections)
        if (!(std::isfinite(p[0]) && std::isfinite(p[1]))) return false;
    return true;
}
} // namespace

SafetyDecision SafetyManager::evaluate(const VehicleConfig& cfg, const SensorFrame& s,
                                       const ControlCommand& cmd, bool valid) {
    SafetyDecision result;
    auto& faults = result.faults;
    if (!valid || !valid_frame(s,cmd)) faults.insert("invalid");
    else faults = cmd.faults;
    const auto& h = s.health;
    if (cmd.halt) faults.insert("halt");
    if (!h.gps) faults.insert("gps");
    if (!h.imu) faults.insert("imu");
    if (!h.lidar) faults.insert("lidar");
    if (!h.motor) faults.insert("motor");
    if (!h.link) faults.insert("link");
    if (!h.packet) faults.insert("packet");
    if (h.jam) faults.insert("jam");
    if (h.battery <= 0) faults.insert("depleted");
    else if (h.battery <= 15) faults.insert("battery");
    if (h.full || h.kg >= cfg.capacity) faults.insert("full");
    result.returning = faults.contains("battery") || faults.contains("full");
    if ((result.returning || cmd.mode == "home") && !cfg.home) faults.insert("home_unavailable");
    if (!h.camera && cmd.mode == "waste" && !result.returning) faults.insert("camera");
    // A camera outage only inhibits vision-guided navigation, never homing.
    if (cmd.mode != "waste" || result.returning) faults.erase("camera");
    for (const char* name : {"halt","depleted","invalid","gps","imu","lidar","motor",
                             "packet","link","home_unavailable","camera"}) {
        if (faults.contains(name)) {
            result.stop = result.inhibit_belt = true;
            result.reason = name;
            return result;
        }
    }
    result.inhibit_belt = result.returning || faults.contains("jam") || cfg.belt_speed <= 0;
    if (result.returning) result.reason = faults.contains("battery") ? "battery" : "full";
    else if (faults.contains("jam")) result.reason = "jam";
    return result;
}

void CommandArbiter::select(MissionStatus& out, const SafetyDecision& d,
                            const ControlCommand& cmd, bool paused) {
    // Never reuse an actuator value from the previous tick.
    out.left = out.right = 0.;
    out.belt = false;
    out.safety_reason = d.reason;
    if (d.stop) {
        out.authority = d.reason == "halt" ? "halt" : "safety";
        out.status = d.reason == "depleted" ? "Enerji tükendi" : "Güvenli duruş";
    } else if (paused) {
        out.authority = "pause";
        out.safety_reason = "paused";
        out.status = "Duraklatıldı";
    } else {
        out.belt = cmd.belt && !d.inhibit_belt;
        if (d.returning) out.authority = "return";
        else if (cmd.mode == "manual") {
            out.authority = "manual";
            out.status = "Manuel kontrol";
            out.left = std::clamp(cmd.left,-1.,1.);
            out.right = std::clamp(cmd.right,-1.,1.);
        } else out.authority = "auto";
    }
}

void NavigationCore::transitions(const std::set<std::string>& faults) {
    state_.events.clear();
    for (const auto& [name,text] : messages) {
        if (faults.contains(name) != faults_.contains(name))
            state_.events.push_back(text + (faults.contains(name) ? "" : " giderildi"));
    }
    faults_ = faults;
}
} // namespace aquasim
