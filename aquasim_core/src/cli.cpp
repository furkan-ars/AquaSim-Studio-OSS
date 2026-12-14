#include "aquasim/navigation.hpp"
#include <cmath>
#include <iostream>

// Closed-loop SIL smoke run using an ideal differential-drive test fixture.
int main() {
    using namespace aquasim;
    NavigationCore core;
    VehicleConfig config;
    config.kinematic = true;
    core.configure(config);
    core.update_world({{{{5,0},1.}}});
    core.set_mission({{{10,0},{10,5}}});
    SensorFrame s;
    s.ranges.assign(360,14.);
    ControlCommand cmd;
    cmd.mode = "astar";
    constexpr double dt = .02;
    for (int i = 0; i < 3000; ++i) {
        s.t = i*dt;
        auto out = core.step(s,cmd,dt);
        if (out.reached == 2) {
            std::cout << "reached=" << out.reached << "/" << out.total << " time=" << s.t << " s\n";
            return 0;
        }
        auto& e = s.estimate;
        e.speed = max_speed*(out.left + out.right)/2;
        e.omega = max_speed*(out.right-out.left)/1.2;
        e.position[0] += dt*e.speed*std::cos(e.yaw);
        e.position[1] += dt*e.speed*std::sin(e.yaw);
        e.yaw += dt*e.omega;
        if (distance(e.position,{5,0}) < hull_radius+1.) return 2;
    }
    return 1;
}
