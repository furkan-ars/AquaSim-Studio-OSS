#pragma once

#include <array>
#include <cstddef>
#include <optional>
#include <set>
#include <string>
#include <vector>

namespace aquasim {

// Simulation coordinates: metres east/north, radians CCW from east.
using Point = std::array<double, 2>;
using Route = std::vector<Point>;
using Area = std::array<double, 4>;
inline constexpr double hull_radius = 1.25;
inline constexpr double max_speed = 1.5;

struct Gains { double kp, ki, kd; };
struct VehicleConfig {
    Gains speed{1.8, .5, .3}, heading{1.5, .04, .35};
    double target_speed = 1., lidar_range = 14., capacity = 5., belt_speed = .6;
    bool kinematic = false, eco = false;
    Area area{-28,-18,28,18};
    std::optional<Point> home = Point{0.,0.};
    int trash_count = 35; // Declared task quota. No object list is available.
};
struct Obstacle { Point center; double radius; };
struct WorldModel { std::vector<Obstacle> chart; };
struct MissionPlan { Route waypoints; };
struct VehicleEstimate { Point position{}; double yaw{}, speed{}, omega{}; };
struct SystemHealth {
    bool gps = true, imu = true, lidar = true, motor = true, link = true;
    bool packet = true, camera = true, jam = false, full = false;
    double battery = 100., kg = 0.;
    int count = 0;
};
struct SensorFrame {
    double t{};
    VehicleEstimate estimate;
    SystemHealth health;
    std::vector<double> ranges; // index 0 ahead, then CCW at 1 degree
    Route detections; // only reported centres, projected using the estimated pose
};
struct ControlCommand {
    std::string mode = "manual";
    double left{}, right{};
    bool belt = false, halt = false;
    std::set<std::string> faults;
};
struct MissionStatus {
    double left{}, right{};
    bool belt = false;
    std::string mode = "manual", status = "Hazır", authority, safety_reason;
    Route route;
    std::optional<Point> target;
    int reached{}, total{};
    std::vector<std::string> events; // only transitions from the current update
};

struct SafetyDecision {
    bool stop{}, returning{}, inhibit_belt{};
    std::string reason;
    std::set<std::string> faults;
};
class SafetyManager {
public:
    static SafetyDecision evaluate(const VehicleConfig&, const SensorFrame&, const ControlCommand&, bool valid);
};
class CommandArbiter {
public:
    static void select(MissionStatus&, const SafetyDecision&, const ControlCommand&, bool paused);
};
class PID {
public:
    double update(double error, double measurement, const Gains&, double dt,
                  double feed = 0., std::optional<double> rate = {});
private:
    double integral_{}, filtered_{};
    std::optional<double> last_;
};

double distance(Point, Point);
bool navigable(Point);
bool clear(Point, Point, const WorldModel&, double margin = hull_radius + .55);
Route astar(Point start, Point goal, const WorldModel&);
Route lawn(const WorldModel&, const Area&);

class NavigationCore {
public:
    void configure(const VehicleConfig&);
    void update_world(const WorldModel&);
    void set_mission(const MissionPlan&);
    void reset();
    void pause() { paused_ = true; }
    void resume() { paused_ = false; }
    const VehicleConfig& config() const { return cfg_; }
    MissionStatus step(const SensorFrame&, const ControlCommand&, double dt);
    MissionStatus reject(); // Unreadable transport frame. Clear control memory.
private:
    VehicleConfig cfg_;
    WorldModel world_;
    MissionPlan mission_;
    MissionStatus state_;
    PID speed_, heading_;
    std::set<std::string> faults_;
    Route goals_, path_, patrol_;
    std::size_t next_{}, patrol_index_{};
    bool paused_{}, restart_ = true;
    int baseline_{};
    double throttle_{}, clock_{}, refresh_{}, last_seen_{};
    void reset_pid();
    void start(const std::string&, const SensorFrame&);
    void transitions(const std::set<std::string>&);
    bool track(const SensorFrame&);
    WorldModel local_chart(const SensorFrame&) const;
    void guide(const SensorFrame&, double);
    void steer(const SensorFrame&, Point, double);
};

} // namespace aquasim
