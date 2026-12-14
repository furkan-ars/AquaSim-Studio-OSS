extends Node3D

# Coordinates are local to the unscaled hull in web/model.js.
const COUNT=16
const LENGTH=0.928
var slats=MultiMesh.new()
var loads=[]
var rail=Node3D.new()
var last_travel=-1.0

func _ready():
    scale=Vector3(1.23,1.3,1.46)
    rail.position=Vector3(0.334,0.154,0)
    rail.rotation.z=-0.405
    add_child(rail)
    var bar=BoxMesh.new()
    bar.size=Vector3(0.014,0.027,0.45)
    var paint=StandardMaterial3D.new()
    paint.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    paint.vertex_color_use_as_albedo=true
    bar.material=paint
    slats.transform_format=MultiMesh.TRANSFORM_3D
    slats.use_colors=true
    slats.mesh=bar
    slats.instance_count=COUNT
    for i in COUNT:
        slats.set_instance_color(i, Color("#ffb431") if i%4==0 else Color("#607a8f"))
    var batch=MultiMeshInstance3D.new()
    batch.multimesh=slats
    rail.add_child(batch)

func update_belt(travel,cargo,meshes):
    if last_travel!=travel:
        last_travel=travel
        for i in COUNT:
            var x=LENGTH*(0.5-fposmod(i/float(COUNT)+travel/1.2,1.0))
            slats.set_instance_transform(i,Transform3D(Basis.IDENTITY,Vector3(x,0.037,0)))
    while loads.size()>cargo.size():
        loads.pop_back().queue_free()
    for i in cargo.size():
        var item=cargo[i]
        if loads.size()==i:
            var part=MeshInstance3D.new()
            part.scale=Vector3(1.0/1.23,1.0/1.3,1.0/1.46)
            rail.add_child(part)
            loads.append(part)
        loads[i].mesh=meshes[item[0]]
        loads[i].position=Vector3(LENGTH*(0.5-item[1]),0.11,0.07 if i%2 else -0.07)
