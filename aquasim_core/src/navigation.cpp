#include "aquasim/navigation.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>
#include <stdexcept>

namespace aquasim {
namespace {
constexpr double pi = std::numbers::pi;
double wrap(double a) {
    double b = std::fmod(a+pi, 2*pi);
    return (b < 0 ? b+2*pi : b) - pi;
}
void require(bool ok, const char* why) {
    if (!ok) throw std::invalid_argument(why);
}
bool in_water(Point p) {
    return std::abs(p[0]) <= 30 && std::abs(p[1]) <= 20;
}
} // namespace

double PID::update(double error, double measurement, const Gains& g, double dt,
                   double feed, std::optional<double> rate) {
    const double derivative = rate.value_or(last_ ? (measurement-*last_)/dt : 0.);
    last_ = measurement;
    filtered_ += (derivative-filtered_)*dt/(.12+dt);
    const double u = feed + g.kp*error + g.ki*integral_ - g.kd*filtered_;
    if (g.ki > 0 && (std::abs(u) < 1 || u*error < 0))
        integral_ = std::clamp(integral_ + error*dt, -1/g.ki, 1/g.ki);
    return std::clamp(u, -1., 1.);
}

void NavigationCore::configure(const VehicleConfig& c) {
    for (const auto& g : {c.speed, c.heading})
        for (double gain : {g.kp,g.ki,g.kd}) require(gain >= 0 && gain <= 100, "Invalid PID gain");
    const auto& a = c.area;
    require(in_water({a[0],a[1]}) && in_water({a[2],a[3]}) &&
            a[0] <= a[2] && a[1] <= a[3], "Invalid area");
    require(!c.home || navigable(*c.home), "Home outside navigable water");
    require(c.target_speed >= 0 && c.target_speed <= max_speed, "Invalid speed");
    require(c.capacity > 0 && c.capacity <= 1e4 && c.belt_speed >= 0 && c.belt_speed <= 10,
            "Invalid conveyor configuration");
    require(c.trash_count >= 0 && c.trash_count <= 100000, "Invalid task quota");
    require(c.lidar_range > 0 && c.lidar_range <= 100, "Invalid LiDAR range");
    if ((c.area != cfg_.area && state_.mode == "lawn") ||
        (c.home != cfg_.home && state_.mode == "home") ||
        (c.trash_count != cfg_.trash_count && state_.mode == "waste")) restart_ = true;
    cfg_ = c;
}

void NavigationCore::set_mission(const MissionPlan& plan) {
    require(plan.waypoints.size() <= 4096, "Too many waypoints");
    for (Point p : plan.waypoints) require(in_water(p), "Waypoint outside water");
    mission_ = plan;
    restart_ = true;
}

void NavigationCore::update_world(const WorldModel& world) {
    require(world.chart.size() <= 256, "Too many obstacles");
    for (const auto& [p,r] : world.chart)
        require(in_water(p) && r > 0 && r <= 30, "Invalid obstacle");
    world_ = world;
    refresh_ = 0;
    if (state_.mode == "lawn") restart_ = true;
}

void NavigationCore::reset_pid() {
    speed_ = PID{};
    heading_ = PID{};
    throttle_ = 0;
}

void NavigationCore::reset() {
    state_ = MissionStatus{};
    goals_.clear();
    path_.clear();
    patrol_.clear();
    faults_.clear();
    paused_ = false;
    restart_ = true;
    clock_ = refresh_ = last_seen_ = 0;
    baseline_ = 0;
    next_ = patrol_index_ = 0;
    reset_pid();
}

void NavigationCore::start(const std::string& mode, const SensorFrame& s) {
    reset_pid();
    restart_ = false;
    path_.clear();
    goals_.clear();
    next_ = 0;
    refresh_ = 0;
    state_.target.reset();
    state_.mode = mode;
    state_.reached = 0;
    if (mode == "home" && cfg_.home) goals_.push_back(*cfg_.home);
    else if (mode == "lawn") goals_ = lawn(world_, cfg_.area);
    else if (mode == "waypoint" || mode == "astar") goals_ = mission_.waypoints;
    state_.route = goals_;
    state_.total = static_cast<int>(goals_.size());
    if (mode == "waste") {
        baseline_ = s.health.count;
        state_.total = std::max(0, cfg_.trash_count-baseline_);
        last_seen_ = clock_;
        patrol_.clear();
        patrol_index_ = 0;
        for (double y : {-13.,0.,13.}) for (double x : {-23.,0.,23.}) {
            Point p{x,y};
            if (clear(p,p,world_)) patrol_.push_back(p);
        }
    }
}

bool NavigationCore::track(const SensorFrame& s) {
    state_.reached = std::clamp(s.health.count-baseline_, 0, state_.total);
    if (state_.reached == state_.total) {
        goals_.clear();
        return false;
    }
    Point pos = s.estimate.position;
    if (!goals_.empty() && (distance(pos,goals_.front()) < .55 || clock_-last_seen_ > 3.000001)) {
        goals_.clear();
        path_.clear();
    }
    const Point reference = goals_.empty() ? pos : goals_.front();
    double best = goals_.empty() ? 1e6 : 1.5;
    std::optional<Point> target;
    for (Point p : s.detections) {
        const double d = distance(p, reference);
        if (d < best && navigable(p) && clear(p,p,world_,hull_radius)) {
            best = d;
            target = p;
        }
    }
    if (target) {
        if (goals_.empty()) refresh_ = 0;
        goals_.assign(1,*target);
        last_seen_ = clock_;
    }
    return goals_.empty();
}

WorldModel NavigationCore::local_chart(const SensorFrame& s) const {
    WorldModel local;
    const Point pos = s.estimate.position;
    for (const auto& o : world_.chart)
        if (state_.mode != "waypoint" || distance(pos,o.center) < o.radius+6)
            local.chart.push_back(o);
    // Rebuild from current LiDAR returns every replan. No hidden moving poses.
    for (std::size_t i = 0; i < s.ranges.size(); i += 12) {
        double r = s.ranges[i];
        if (r >= std::min(cfg_.lidar_range-.1,5.)) continue;
        double angle = s.estimate.yaw + i*pi/180.;
        Point p{pos[0] + r*std::cos(angle), pos[1] + r*std::sin(angle)};
        if (std::abs(p[0]) < 29.6 && std::abs(p[1]) < 19.6 && clear(p,p,local,.45))
            local.chart.push_back({p,.3});
    }
    return local;
}

void NavigationCore::guide(const SensorFrame& s, double dt) {
    const auto pos = s.estimate.position;
    const bool searching = state_.mode == "waste" && track(s);
    if (searching) {
        state_.status = "Çöp aranıyor";
        state_.route.clear();
        state_.target.reset();
        if (clock_-last_seen_ < 10.-1e-8 || patrol_.empty()) {
            state_.left = -.27;
            state_.right = .27;
            return;
        }
        if (distance(pos,patrol_[patrol_index_]) < 1.) {
            patrol_index_ = (patrol_index_+1) % patrol_.size();
            refresh_ = 0;
        }
    } else if (state_.mode != "waste" && next_ < goals_.size() && distance(pos,goals_[next_]) <= .75) {
        ++next_;
        ++state_.reached;
        path_.clear();
        refresh_ = 0;
        if (next_ == goals_.size()) state_.events.emplace_back("Rota tamamlandı");
    }
    if (!searching && next_ >= goals_.size()) {
        state_.status = state_.total || state_.mode == "waste" ? "Görev tamamlandı" : "Rota bekleniyor";
        state_.route.clear();
        state_.target.reset();
        return;
    }
    Point goal = searching ? patrol_[patrol_index_] : goals_[next_];
    if (clock_ + 1e-8 >= refresh_) {
        refresh_ = clock_ + .5;
        path_ = astar(pos,goal,local_chart(s));
        if (path_.empty() && state_.status != "Yol kapalı") state_.events.emplace_back("Yol kapalı");
    }
    if (path_.empty()) {
        state_.status = "Yol kapalı";
        state_.target.reset();
        state_.route.assign(goals_.begin()+next_,goals_.end());
        reset_pid();
        return;
    }
    if (path_.size() > 1 && distance(pos,path_.front()) < .5) path_.erase(path_.begin());
    state_.status = searching ? "Çöp aranıyor" : state_.mode == "home" ? "Eve dönüyor" : "Rota izleniyor";
    state_.target = path_.front();
    state_.route = path_;
    if (!searching) state_.route.insert(state_.route.end(),goals_.begin()+next_+1,goals_.end());
    steer(s,path_.front(),dt);
}

void NavigationCore::steer(const SensorFrame& s, Point target, double dt) {
    const auto& e = s.estimate;
    const auto pos = e.position;
    double error = wrap(std::atan2(target[1]-pos[1], target[0]-pos[0])-e.yaw);
    double turn = heading_.update(error,e.yaw,cfg_.heading,dt,0.,e.omega);
    double speed = std::min({cfg_.target_speed, cfg_.eco ? .85 : max_speed,
                             std::max(.35,.65*distance(pos,target))}) *
                   std::pow(std::max(0., std::cos(error)),3);
    const auto& scan = s.ranges;
    if (!scan.empty()) {
        double ahead = std::min(*std::min_element(scan.begin(),scan.begin()+13),
                                *std::min_element(scan.end()-12,scan.end()));
        if (ahead < std::min(cfg_.lidar_range,2.5)) {
            speed *= std::clamp((ahead-hull_radius-.15)/1.1, 0., 1.);
            if (std::abs(error) < .25 && speed < .1)
                turn = std::accumulate(scan.begin()+15,scan.begin()+60,0.) >=
                       std::accumulate(scan.end()-60,scan.end()-15,0.) ? .5 : -.5;
        }
    }
    double drive = speed_.update(speed-e.speed,e.speed,cfg_.speed,dt,speed/max_speed);
    if (cfg_.kinematic) {
        throttle_ += (drive-throttle_)*dt/.7;
        drive = throttle_;
    }
    state_.left = std::clamp(drive-turn,-1.,1.);
    state_.right = std::clamp(drive+turn,-1.,1.);
}

MissionStatus NavigationCore::reject() {
    return step(SensorFrame{}, ControlCommand{}, 0.);
}

MissionStatus NavigationCore::step(const SensorFrame& s, const ControlCommand& cmd, double dt) {
    auto decision = SafetyManager::evaluate(cfg_,s,cmd,dt >= 1e-5 && dt <= .2);
    transitions(decision.faults);
    if (!paused_ && !decision.stop) {
        const std::string mode = decision.returning ? "home" : cmd.mode;
        if (restart_ || mode != state_.mode) start(mode,s);
    }
    CommandArbiter::select(state_,decision,cmd,paused_);
    if (decision.stop) {
        reset_pid();
        refresh_ = 0;
    } else if (!paused_) {
        if (state_.mode != "manual") guide(s,dt);
        clock_ += dt;
    }
    return state_;
}
} // namespace aquasim
