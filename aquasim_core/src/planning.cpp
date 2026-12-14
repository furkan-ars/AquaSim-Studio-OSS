#include "aquasim/navigation.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <map>
#include <queue>
#include <tuple>

namespace aquasim {

double distance(Point a, Point b) { return std::hypot(a[0]-b[0], a[1]-b[1]); }

bool navigable(Point p) {
    return std::abs(p[0]) <= 30-hull_radius && std::abs(p[1]) <= 20-hull_radius;
}

bool clear(Point a, Point b, const WorldModel& world, double margin) {
    const double dx = b[0]-a[0], dy = b[1]-a[1], norm = dx*dx + dy*dy;
    for (const auto& [center, radius] : world.chart) {
        const double x = center[0]-a[0], y = center[1]-a[1];
        const double k = norm ? std::clamp((x*dx+y*dy)/norm, 0., 1.) : 0.;
        if (std::hypot(x-k*dx, y-k*dy) < radius + margin) return false;
    }
    return true;
}

// Deterministic tie-breaks match the Python reference: (f, g, x, y).
// Grid is bounded to 57 x 37 points. Each edge is swept, not just its endpoints.
Route astar(Point start, Point goal, const WorldModel& world) {
    if (!navigable(goal) || !clear(goal, goal, world, hull_radius) ||
        !(std::abs(start[0]) <= 100 && std::abs(start[1]) <= 100)) return {};
    double margin = hull_radius + .55;
    for (const auto& [center, radius] : world.chart)
        for (auto p : {start, goal}) margin = std::min(margin, distance(p,center)-radius);
    margin = std::max(hull_radius - 1e-5, margin - 1e-8);
    if (clear(start, goal, world, margin)) return {goal};
    using Entry = std::tuple<double,double,Point>;
    std::priority_queue<Entry, std::vector<Entry>, std::greater<>> open;
    std::map<Point,double> cost{{start,0.}};
    std::map<Point,Point> parent;
    open.emplace(0.,0.,start);
    while (!open.empty()) {
        auto [f, g, a] = open.top();
        open.pop();
        if (g > cost.at(a)) continue;
        if (clear(a, goal, world, margin)) {
            Route reverse{goal}, result;
            while (a != start) {
                reverse.push_back(a);
                a = parent.at(a);
            }
            // Collapse unnecessary intermediate points, preserving clearance.
            while (!reverse.empty()) {
                auto i = std::find_if(reverse.begin(), reverse.end(),
                    [&](Point p) { return clear(a, p, world, margin); });
                if (i == reverse.end()) return {};
                a = *i;
                result.push_back(a);
                reverse.erase(i,reverse.end());
            }
            return result;
        }
        int cx = static_cast<int>(std::nearbyint(a[0]));
        int cy = static_cast<int>(std::nearbyint(a[1]));
        for (int x = std::max(-28,cx-1); x <= std::min(28,cx+1); ++x) {
            for (int y = std::max(-18,cy-1); y <= std::min(18,cy+1); ++y) {
                Point b{double(x),double(y)};
                const double ng = g + distance(a,b);
                auto old = cost.find(b);
                if ((old == cost.end() || ng < old->second) && clear(a,b,world,margin)) {
                    parent[b] = a;
                    cost[b] = ng;
                    open.emplace(ng+distance(b,goal), ng, b);
                }
            }
        }
    }
    return {};
}

Route lawn(const WorldModel& world, const Area& area) {
    Route points;
    const int first = std::max(-28, int(std::nearbyint(area[0])));
    const int end = std::min(28, int(std::nearbyint(area[2])));
    for (int y = std::max(-18,int(std::nearbyint(area[1])));
         y <= std::min(18,int(std::nearbyint(area[3]))); ++y) {
        Route row;
        std::optional<int> start;
        for (int x = first; x <= end+1; ++x) {
            Point p{double(x),double(y)};
            if (x <= end && clear(p,p,world)) {
                if (!start) start = x;
            } else if (start) {
                row.push_back({double(*start),double(y)});
                if (x-1 != *start) row.push_back({double(x-1),double(y)});
                start.reset();
            }
        }
        if (y % 2) std::reverse(row.begin(),row.end());
        points.insert(points.end(),row.begin(),row.end());
    }
    return points;
}

} // namespace aquasim
