extends RefCounted

# Operate in spherical coordinates. Interpolating two eye positions directly
# could pass through the hull during a 180 degree return to follow.
var mode = ""
var follow_id = -1
var anchor = Vector3.ZERO
var heading = 0.0
var origin_angle = 0.0
var angle = 0.0
var pitch = 0.0
var radius = 0.0
var center = Vector3.ZERO
var fov = 60.0
var start = []
var pan = Vector3.ZERO
var arc = 0.0
var elapsed = 0.0
var duration = 0.0
var max_step = 0.0
var moving_frames = 0

func update(ship, c, follow, dt):
    var vessel = Vector3(ship[1], 0.26, ship[3])
    var yaw = ship[4]
    var next = "rear" if c[4] else c[3]
    var initial = mode.is_empty()
    var changed = next != mode or follow != follow_id
    var smoothing = c[6] if c.size()>6 else 120.0
    var relative = c.size()<=7 or c[7]=="vessel"
    if changed:
        mode = next
        follow_id = follow
        anchor = vessel
        origin_angle = yaw
        start = [angle, pitch, radius, center, fov]
        elapsed = 0.0
        duration = 0.0 if initial or smoothing==0 else clampf(smoothing*0.0035,0.24,0.6)
    var target = vessel
    var a = yaw+c[0]
    var p = c[1]
    var r = c[2]
    var lens = c[5]
    var attached = true
    match mode:
        "top":
            p = 1.48
            r *= 2.2
        "belt":
            a += PI-0.25
            p = clampf(p+0.20,0.09,1.49)
            r = maxf(1.8,r*0.57)
        "free","fixed","orbit":
            if mode!="orbit" or not relative:
                attached = false
                a = (PI/2 if mode=="fixed" else origin_angle)+c[0]
            if mode=="free":
                target = anchor
            elif mode=="fixed":
                target = Vector3(0,0.26,0)
        "fpv","rear":
            a = yaw+PI if mode=="rear" else a
            p = 0.16 if mode=="rear" else p
            target = vessel+Vector3(0.12*cos(yaw),0.58,-0.12*sin(yaw))
            r = 0.0
            lens = clampf(lens*c[2]/5.0,15,110)
    var weight = 1.0 if initial or smoothing==0 else 1.0-exp(-dt*3000.0/smoothing)
    var goal_pan = Vector3.ZERO
    if c.size()>9 and mode not in ["fpv","rear"]:
        goal_pan = Vector3(c[8],0,c[9])
    pan = pan.lerp(goal_pan,1.0 if changed else weight)
    target += pan
    var previous = angle
    var old_radius = radius
    var old_pitch = pitch
    var old_center = center
    if elapsed<duration and smoothing>0:
        elapsed = minf(elapsed+dt,duration)
        var k = smoothstep(0.0,duration,elapsed)
        # Keep the chosen side of a half turn while the vessel is turning.
        if changed:
            arc = wrapf(a-start[0],-PI,PI)
        arc += wrapf(a-start[0]-arc,-PI,PI)
        angle = start[0]+arc*k
        pitch = lerpf(start[1],p,k)
        radius = lerpf(start[2],r,k)
        center = start[3].lerp(target,k)
        fov = lerpf(start[4],lens,k)
    else:
        elapsed = duration
        var k = weight
        # Filter operator input, never add extra lag to interpolated hull motion.
        if attached:
            angle += wrapf(yaw-heading,-PI,PI)
        angle += wrapf(a-angle,-PI,PI)*k
        pitch = lerpf(pitch,p,k)
        radius = lerpf(radius,r,k)
        fov = lerpf(fov,lens,k)
        center = target
    # A burst of delayed trackpad events must not turn the camera a half
    # revolution in one draw. Continue toward the goal on subsequent frames.
    if not initial and smoothing>0:
        var limit = minf(0.22,12.0*dt)
        angle = previous+clampf(wrapf(angle-previous,-PI,PI),-limit,limit)
        pitch = old_pitch+clampf(pitch-old_pitch,-limit,limit)
        var zoom_limit = maxf(1.0,old_radius)*minf(0.18,10.0*dt)
        radius = old_radius+clampf(radius-old_radius,-zoom_limit,zoom_limit)
    heading = yaw
    angle = wrapf(angle,-PI,PI)
    if not initial:
        var step = absf(wrapf(angle-previous,-PI,PI))
        max_step = maxf(max_step,step)
        if step>0.0001 or absf(radius-old_radius)>0.0001 or absf(pitch-old_pitch)>0.0001 or center.distance_to(old_center)>0.0001:
            moving_frames += 1
    var forward = Vector3(cos(angle)*cos(pitch),-sin(pitch),-sin(angle)*cos(pitch))
    var eye = center-forward*radius
    var look = eye+forward
    return [eye.x,eye.y,eye.z,look.x,look.y,look.z]
