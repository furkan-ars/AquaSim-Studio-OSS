#include <pybind11/pybind11.h>
#import <Foundation/Foundation.h>

namespace {
// One token per playing window. Keep the simulation clock running when focus
// changes, without requesting that the display or the system stay awake.
class SimulationActivity {
    id token = nil;
public:
    SimulationActivity() = default;
    SimulationActivity(const SimulationActivity&) = delete;
    SimulationActivity& operator=(const SimulationActivity&) = delete;
    ~SimulationActivity() { set_active(false); }

    bool active() const { return token != nil; }
    void set_active(bool enabled) {
        if (enabled == active()) return;
        @autoreleasepool {
            NSProcessInfo *info = NSProcessInfo.processInfo;
            if (enabled) {
                token = [info beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep
                                                reason:@"AquaSim simulation playback"];
            } else {
                [info endActivity:token];
                token = nil;
            }
        }
    }
};
}

void bind_simulation_activity(pybind11::module_& m) {
    pybind11::class_<SimulationActivity>(m, "SimulationActivity")
        .def(pybind11::init<>())
        .def_property("active", &SimulationActivity::active, &SimulationActivity::set_active);
}
