extends "res://Preview.gd"

# The parent owns physics, mission selection, recording and simulation time.
var history = []
var last_packet = 0.0
var next_beat = 0.0
var next_label = 0.0
var first_drawn = false
var exposure = 0
var presented = 0
var drive = {}
var boost = false
var rig = preload("res://CameraRig.gd").new()
var warm_start = 0
var stable = 0
var gaps = []
var max_packet_age = 0
var previous_route = []
var previous_position = Vector2.INF
var weather = []
var origin_ms = 0.0
var sample_start = 0
var sample_n = 0
var last_draw = 0
var max_gap = 0.0
var slow = 0
var path_mesh = ImmediateMesh.new()
var path_mat = StandardMaterial3D.new()
var marker = MeshInstance3D.new()
const KEYS = {KEY_W:"W",KEY_A:"A",KEY_S:"S",KEY_D:"D",KEY_UP:"W",KEY_LEFT:"A",KEY_DOWN:"S",KEY_RIGHT:"D"}

func _ready():
    var args = OS.get_cmdline_user_args()
    if args.size()!=1 or not args[0].is_valid_int():
        get_tree().quit(2)
        return
    folder=ProjectSettings.globalize_path("res://baked")
    build_scene()
    if info.method!="mobile" or receiver.bind(0,"127.0.0.1",1048576)!=OK:
        get_tree().quit(2)
        return
    if receiver.connect_to_host("127.0.0.1",int(args[0]))!=OK:
        get_tree().quit(2)
        return
    var line = MeshInstance3D.new()
    line.mesh=path_mesh
    path_mat.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    path_mat.albedo_color=Color("#69ffe7")
    add_child(line)
    var ring=TorusMesh.new()
    ring.inner_radius=0.30
    ring.outer_radius=0.39
    marker.mesh=ring
    marker.material_override=path_mat
    marker.visible=false
    add_child(marker)
    DisplayServer.window_set_title("AquaSim Studio  ·  Godot Mobile  ·  Canlı simülasyon")
    build_hud("P  Başlat / Duraklat     WASD  Sür     Boşluk  Durdur     E  Bant     F  Takip     H  Gizle     F11  Tam ekran     Esc  Çık")
    status.text="AquaSim’e bağlanıyor…"
    get_window().focus_exited.connect(release_input)
    RenderingServer.frame_post_draw.connect(after_draw)
    last_packet=Time.get_ticks_msec()
    print("AQUA ready ",receiver.get_local_port())

func after_draw():
    if history.is_empty():
        return
    var now=Time.get_ticks_usec()
    if not first_drawn:
        # Submit all scene materials before swapping out the usable Qt view.
        # The first callback alone doesn't mean the GPU has finished the work.
        if warm_start==0:
            warm_start=now
            RenderingServer.force_sync()
        else:
            var gap=(now-last_draw)/1000.0
            max_gap=max(max_gap,gap)
            stable=stable+1 if gap<maxf(40.0,1500.0/Engine.max_fps) else 0
        last_draw=now
        if stable<8 and now-warm_start<2000000:
            return
        print("AQUA warmup ",JSON.stringify({"ms":(now-warm_start)/1000.0,"worst_ms":max_gap,"stable":stable}))
        max_gap=0.0
        rig.max_step=0.0
        rig.moving_frames=0
        first_drawn=true
        print("AQUA drawn")
        sample_start=now
        return
    if exposure!=presented:
        presented=exposure
        print("AQUA exposure ",presented)
    var gap_us=now-last_draw
    last_draw=now
    # Repainting the last known pose is not evidence of fresh telemetry.
    if latest[6].running and not latest[6].session:
        max_packet_age=max(max_packet_age,Time.get_ticks_msec()-last_packet)
    gaps.append(gap_us)
    max_gap=max(max_gap,gap_us/1000.0)
    slow+=int(gap_us>100000)
    sample_n+=1
    if now-sample_start>=1000000:
        var fps=sample_n*1000000.0/(now-sample_start)
        var data={"fps":fps,"worst_ms":max_gap,"above100":slow,"t":latest[2],"n":actors.size(),
            "mode":latest[6].mode,"travel":conveyor.last_travel,"loads":conveyor.loads.size(),
            "angle":offset,"distance":distance,"slat":conveyor.slats.get_instance_transform(0).origin.x,
            "camera":rig.mode,"step_deg":rad_to_deg(rig.max_step),"moving":rig.moving_frames,
            "packet_age_ms":max_packet_age,"frames":sample_n,"elapsed_us":now-sample_start,"gaps_us":gaps}
        print("AQUA stats ",JSON.stringify(data))
        sample_start=now
        gaps.clear()
        max_packet_age=0
        sample_n=0
        max_gap=0.0
        slow=0
        rig.max_step=0.0
        rig.moving_frames=0

func release_input():
    drive.clear()
    boost=false
    print("AQUA release")

func _unhandled_input(event):
    if event is InputEventKey:
        var key=event.keycode
        if event.echo:
            return
        if event.pressed and (event.meta_pressed or event.ctrl_pressed or event.alt_pressed):
            return
        if KEYS.has(key) or key==KEY_SHIFT:
            if key==KEY_SHIFT:
                boost=event.pressed
            elif event.pressed:
                drive[key]=KEYS[key]
            else:
                drive.erase(key)
            if drive.is_empty():
                print("AQUA release")
            else:
                print("AQUA keys ","".join(drive.values()),"+" if boost else "")
            return
        if not event.pressed:
            return
        match key:
            KEY_SPACE:
                release_input()
                print("AQUA halt")
            KEY_P:
                release_input()
                print("AQUA play")
            KEY_E: print("AQUA belt")
            KEY_F11, KEY_TAB:
                get_window().mode=Window.MODE_WINDOWED if get_window().mode==Window.MODE_FULLSCREEN else Window.MODE_FULLSCREEN
            KEY_ESCAPE:
                if get_window().mode==Window.MODE_FULLSCREEN:
                    get_window().mode=Window.MODE_WINDOWED
                else:
                    release_input()
                    get_tree().quit()
            KEY_F, KEY_H: super._unhandled_input(event)
        return
    super._unhandled_input(event)

func set_weather(meta):
    var setting=[meta.visibility,meta.environment,meta.amplitude]
    if setting==weather:
        return
    weather=setting
    var night=meta.visibility=="night"
    var fog=meta.visibility=="fog"
    var pool=meta.environment=="pool"
    var colors={
        "sky":"07172d" if night else ("93acb9" if fog else "438fcb"),
        "horizon":"27425e" if night else ("c3d3da" if fog else "d8f2fa"),
        "water":"031f32" if night else ("007ba9" if pool else "07526a"),
        "shallows":"0a525e" if night else ("4cdbea" if pool else "38c0ae")}
    for mat in materials.values():
        for name in colors:
            var rgb=Color(colors[name]).srgb_to_linear()
            mat.set_shader_parameter(name,Vector3(rgb.r,rgb.g,rgb.b))
        mat.set_shader_parameter("night",float(night))
        mat.set_shader_parameter("pool",float(pool))
        mat.set_shader_parameter("amplitude",meta.amplitude)
        mat.set_shader_parameter("fogDensity",0.069 if fog else (0.018 if night else 0.011))

func navigation(frame):
    var points=frame[6].route
    var target=frame[6].target
    if not target and not points.is_empty():
        target=points[0]
    marker.visible=target!=null and target.size()>=2
    if marker.visible:
        marker.position=Vector3(target[0],0.15,-target[1])
    var pos=Vector2(frame[5][0][1],frame[5][0][3])
    if points==previous_route and (points.is_empty() or previous_position==pos):
        return
    previous_position=pos
    previous_route=points
    path_mesh.clear_surfaces()
    if not points.is_empty():
        path_mesh.surface_begin(Mesh.PRIMITIVE_LINE_STRIP,path_mat)
        path_mesh.surface_add_vertex(Vector3(frame[5][0][1],0.13,frame[5][0][3]))
        for point in points:
            path_mesh.surface_add_vertex(Vector3(point[0],0.13,-point[1]))
        path_mesh.surface_end()

func accept_frame(f,now):
    var meta=f[6]
    var old=null if history.is_empty() else history.back()
    if old!=null and f[0]<=old[0]:
        return
    last_packet=now
    var reset=old==null or old[6].generation!=meta.generation or old[6].session!=meta.session
    if reset or not meta.running or not old[6].running or f[2]<old[2] or f[2]-old[2]>0.16 or old[5].size()!=f[5].size():
        history.clear()
        origin_ms=now-f[2]*1000.0
    elif f[2]==old[2]:
        history.pop_back()
    else:
        var error=now-f[2]*1000.0-origin_ms
        origin_ms+=error if abs(error)>140 else error*0.10
    history.append(f)
    if history.size()>10:
        history.pop_front()
    if reset or not meta.running:
        if not drive.is_empty():
            release_input()
    Engine.max_fps=int(meta.fps)
    set_weather(meta)
    navigation(f)

func sample(now):
    var head=history.back()
    if history.size()<2 or head[6].session!=0:
        return head.duplicate()
    var t=(now-origin_ms)/1000.0-(0.036 if head[6].mode=="Manuel" else 0.068)
    var i=1
    while i<history.size()-1 and history[i][2]<t:
        i+=1
    var a=history[i-1]
    var b=history[i]
    var alpha=clampf((t-a[2])/(b[2]-a[2]),0.0,1.0)
    var result=b.duplicate()
    result[2]=lerpf(a[2],b[2],alpha)
    result[6]=b[6].duplicate()
    result[6].travel=lerpf(a[6].travel,b[6].travel,alpha)
    if a[6].cargo.size()==b[6].cargo.size():
        result[6].cargo=b[6].cargo.duplicate(true)
        for j in result[6].cargo.size():
            result[6].cargo[j][1]=lerpf(a[6].cargo[j][1],b[6].cargo[j][1],alpha)
    result[5]=[]
    for j in b[5].size():
        var left=a[5][j]
        var right=b[5][j]
        var obj=right.duplicate()
        for k in [1,2,3]:
            obj[k]=lerpf(left[k],right[k],alpha)
        obj[4]=lerp_angle(left[4],right[4],alpha)
        result[5].append(obj)
    return result

func _process(_delta):
    var now=Time.get_ticks_msec()
    # A delayed swap can leave dozens of obsolete snapshots queued. Drain
    # those without repeatedly rebuilding the path or mixing old timestamps.
    var backlog=receiver.get_available_packet_count()>5
    if backlog:
        while receiver.get_available_packet_count()>1:
            receiver.get_packet()
        history.clear()
    while receiver.get_available_packet_count()>0:
        var msg=JSON.parse_string(receiver.get_packet().get_string_from_utf8())
        if msg is Array and msg.size()==7:
            accept_frame(msg,now)
    if now-last_packet>5000:
        get_tree().quit(3)
        return
    if now-last_packet>500:
        status.text="Bağlantı bekleniyor…"
        if not drive.is_empty():
            release_input()
        return
    if now>=next_beat:
        print("AQUA beat")
        next_beat=now+100
    if history.is_empty():
        return
    var f=sample(now)
    # Operator controls follow the newest packet even when physics is buffered.
    var current=history.back()[6]
    exposure=int(current.get("exposure",0))
    var controls=current.get("camera")
    if controls:
        f[3]=rig.update(f[5][0],controls,current.follow,minf(_delta,0.05))
        offset=wrapf(rig.angle-f[5][0][4],-PI,PI)
        distance=rig.radius
        camera.fov=rig.fov
        hud.visible=false
        draw_boat(f)
    else:
        orbit_camera(f)
    if now>=next_label:
        var meta=f[6]
        var phase="TEKRAR" if meta.session else ("CANLI" if meta.running else "DURAKLATILDI")
        status.text="%s   ·   %s   ·   %.1f sn   ·   %d FPS\n%.2f m/s   ·   Pil %%%.0f   ·   Atık %d/%d   ·   Bant %s" % [
            phase,meta.mode,f[2],Engine.get_frames_per_second(),meta.speed,meta.battery,meta.count,meta.total,"açık" if meta.belt else "kapalı"]
        next_label=now+150
