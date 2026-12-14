#include "aquasim/navigation.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace aquasim;

void check(bool success, const char* test) {
    if (!success) throw std::runtime_error(test);
}
int main() {
    NavigationCore core;
    WorldModel world{{{{5.,0.},1.}}};
    Point p{0.,0.};
    auto path = astar(p,{10.,0.},world);
    check(path.size() >= 2 && path.back() == Point{10.,0.}, "detour");
    for (auto q : path) {
        check(clear(p,q,world,hull_radius),"segment clearance");
        p = q;
    }
    check(astar({0,0},{5,0},world).empty(),"blocked goal");
    check(lawn({}, {-4,-3,4,3}).size() == 14, "swaths");
    PID pid;
    for (int i=0; i<500; ++i) check(pid.update(10,0,{1,1,0},.02) == 1,"saturation");
    check(pid.update(0,0,{1,1,0},.02) == 0,"anti-windup");
    SensorFrame frame;
    ControlCommand cmd;
    cmd.left = .4;
    cmd.right = 1;
    cmd.belt = true;
    check(core.step(frame,cmd,.02).authority == "safety","missing scan");
    frame.ranges.assign(360,14.);
    auto out = core.step(frame,cmd,.02);
    check(out.left == .4 && out.right == 1 && out.belt,"manual");
    frame.health.battery = 10;
    frame.estimate.position = {-8,0};
    frame.health.link = false;
    out = core.step(frame,cmd,.02);
    check(out.authority == "safety" && !out.left && !out.right && !out.belt,"safety first");
    frame.health.link = true;
    out = core.step(frame,cmd,.02);
    check(out.authority == "return" && out.mode == "home" && out.left > 0,"return");
    core.pause();
    check(core.step(frame,cmd,.02).authority == "pause","paused");
    core.resume();
    check(core.step(frame,cmd,.02).authority == "return","resume");
    frame.estimate.speed = NAN;
    check(core.step(frame,cmd,.02).safety_reason == "invalid","invalid frame");
    std::cout << "All core invariants passed\n";
}
