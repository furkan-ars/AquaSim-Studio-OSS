extends Node3D

var folder = ProjectSettings.globalize_path("res://").path_join("../../build/renderer-lab/data").simplify_path()
var output = ""
var camera = Camera3D.new()
var receiver = PacketPeerUDP.new()
var meshes = {}
var materials = {}
var actors = []
var timings = []
var latest = []
var preview = []
var clock = 0.0
var rendering = false
var screenshot = false
var ending = false
var info = {}

func material(label):
    if materials.has(label):
        return materials[label]
    var shader = Shader.new()
    shader.code = FileAccess.get_file_as_string(folder.path_join(label+".gdshader"))
    var mat = ShaderMaterial.new()
    mat.shader = shader
    if label=="water":
        var pix = FileAccess.get_file_as_bytes(folder.path_join("noise.rgba"))
        var img = Image.create_from_data(256,256,false,Image.FORMAT_RGBA8,pix)
        img.generate_mipmaps()
        mat.set_shader_parameter("noiseMap", ImageTexture.create_from_image(img))
    materials[label]=mat
    return mat

func load_model(label, count):
    var data = FileAccess.get_file_as_bytes(folder.path_join(label+".bin"))
    var a = []
    a.resize(Mesh.ARRAY_MAX)
    a[Mesh.ARRAY_VERTEX] = data.slice(0,12*count).to_vector3_array()
    a[Mesh.ARRAY_NORMAL] = data.slice(12*count,24*count).to_vector3_array()
    a[Mesh.ARRAY_COLOR] = data.slice(24*count,40*count).to_color_array()
    a[Mesh.ARRAY_INDEX] = data.slice(40*count).to_int32_array()
    var geo = ArrayMesh.new()
    geo.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,a)
    geo.surface_set_material(0,material(label if label in ["water","sky"] else "solid"))
    meshes[label]=geo

func add_model(label):
    var part = MeshInstance3D.new()
    part.mesh = meshes[label]
    add_child(part)
    return part

func _ready():
    OS.low_processor_usage_mode = false
    var args = OS.get_cmdline_user_args()
    if args.size()>=2:
        output = args[0]
        folder = args[1]
    build_scene()
    if output=="":
        preview=JSON.parse_string(FileAccess.get_file_as_string(folder.path_join("preview.json")))
        return
    start_measurement()

func build_scene():
    var manifest = JSON.parse_string(FileAccess.get_file_as_string(folder.path_join("meshes.json")))
    for label in manifest:
        load_model(label, int(manifest[label][0]))
    for label in ["sky","water","coast"]:
        add_model(label)
    camera.fov=55.0
    camera.near=0.05
    camera.far=360.0
    add_child(camera)
    camera.current=true
    info={"method":RenderingServer.get_current_rendering_method(),"driver":RenderingServer.get_current_rendering_driver_name(),"device":RenderingServer.get_video_adapter_name(),"version":Engine.get_version_info().string}
    print("BACKEND ",JSON.stringify(info))

func start_measurement():
    var error=receiver.bind(0,"127.0.0.1",1048576)
    if error!=OK:
        get_tree().quit(2)
        return
    RenderingServer.frame_post_draw.connect(capture)
    var f=FileAccess.open(output.path_join("ready"),FileAccess.WRITE)
    f.store_string(str(receiver.get_local_port()))
    f.close()

func pose(frame):
    latest=frame
    var eye=Vector3(frame[3][0],frame[3][1],frame[3][2])
    var target=Vector3(frame[3][3],frame[3][4],frame[3][5])
    camera.look_at_from_position(eye,target,Vector3.UP)
    var ship=frame[5][0]
    for mat in materials.values():
        mat.set_shader_parameter("eye",eye)
    var water=materials.water
    water.set_shader_parameter("clockS",frame[2])
    water.set_shader_parameter("boat",Vector3(ship[1],ship[3],ship[4]))
    water.set_shader_parameter("power",frame[4])
    while actors.size()>frame[5].size():
        actors.pop_back().queue_free()
    for i in frame[5].size():
        var row=frame[5][i]
        if actors.size()<=i:
            actors.append(add_model(row[0]))
        var part=actors[i]
        var shape="hull" if i==0 and output=="" else row[0]
        if part.mesh!=meshes[shape]:
            part.mesh=meshes[shape]
        part.position=Vector3(row[1],row[2],row[3])
        part.rotation.y=row[4]
        part.scale=Vector3.ONE*float(row[5])

func _process(delta):
    clock+=delta
    if output=="":
        if preview.size()>0:
            pose(preview[int(clock*50)%preview.size()])
        return
    if clock>180:
        get_tree().quit(2)
        return
    var frame=null
    while receiver.get_available_packet_count()>0:
        var msg=JSON.parse_string(receiver.get_packet().get_string_from_utf8())
        if msg is Array:
            frame=msg
    if frame==null:
        return
    if frame[0]==-3:
        if not ending:
            ending=true
            finish()
        return
    pose(frame)
    rendering=frame[0]>=0
    if frame[0]==-2 and not info.has("size"):
        screenshot=true

func capture():
    if latest.size()==0 or ending:
        return
    if screenshot:
        screenshot=false
        var image=get_viewport().get_texture().get_image()
        image.save_png(output.path_join("scene.png"))
        info["size"]=[image.get_width(),image.get_height()]
    if rendering:
        timings.append([Time.get_unix_time_from_system()*1000,latest[0],latest[1]])

func finish():
    get_viewport().get_texture().get_image().save_png(output.path_join("end.png"))
    info["draws"]=RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
    var f=FileAccess.open(output.path_join("result.json"),FileAccess.WRITE)
    f.store_string(JSON.stringify({"info":info,"frames":timings},"",true,true))
    f.close()
    get_tree().quit()
