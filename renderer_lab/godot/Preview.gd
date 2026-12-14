extends "res://Lake.gd"

# Local preview only. Benchmarks instantiate Lake.tscn and never draw this overlay.
var conveyor=preload("res://Conveyor.gd").new()
var offset=0.0
var tilt=0.408
var distance=4.9
var stopped=false
var hud=CanvasLayer.new()
var status=Label.new()
var cursor=0.0

func _ready():
    if FileAccess.file_exists("res://baked/preview.json"):
        folder=ProjectSettings.globalize_path("res://baked")
    super._ready()
    DisplayServer.window_set_title("AquaSim · Godot 4.8 · Kayıtlı sürüş")
    build_hud("Sürükle · Döndür     Kaydır · Yakınlaş     F · Takip     Boşluk · Duraklat     R · Baştan     H · Gizle")

func build_hud(hint):
    add_child(hud)
    var card=PanelContainer.new()
    var style=StyleBoxFlat.new()
    style.bg_color=Color(0.02,0.095,0.16,0.90)
    style.set_corner_radius_all(12)
    style.set_content_margin_all(16)
    card.add_theme_stylebox_override("panel",style)
    hud.add_child(card)
    card.position=Vector2(22,22)
    var lines=VBoxContainer.new()
    card.add_child(lines)
    var label=Label.new()
    label.text="AQUASIM    /    GODOT 4.8     ·     "+info.method.to_upper()
    label.add_theme_color_override("font_color",Color("#50e6cf"))
    label.add_theme_font_size_override("font_size",17)
    lines.add_child(label)
    status.add_theme_font_size_override("font_size",20)
    lines.add_child(status)
    var help=Label.new()
    help.text=hint
    help.add_theme_font_size_override("font_size",18)
    help.add_theme_constant_override("outline_size",5)
    help.add_theme_color_override("font_outline_color",Color("#11364a"))
    hud.add_child(help)
    help.position=Vector2(28,665)

func _process(delta):
    if preview.is_empty():
        return
    if not stopped:
        cursor=fmod(cursor+delta,preview.size()/50.0)
    var f=preview[int(cursor*50.0)].duplicate()
    orbit_camera(f)
    status.text=("Duraklatıldı" if stopped else "Tekrar")+"   ·   %.1f sn   ·   %d FPS" % [cursor,Engine.get_frames_per_second()]

func orbit_camera(f):
    var v=f[5][0]
    var angle=v[4]+offset
    var dx=cos(tilt)*distance
    f[3]=[v[1]-dx*cos(angle),0.26+distance*sin(tilt),v[3]+dx*sin(angle),v[1],0.26,v[3]]
    draw_boat(f)

func draw_boat(f):
    # The offline preview demonstrates a constant 0.6 m/s belt.
    var travel=f[6].travel if f.size()>6 else f[2]*0.6
    var cargo=f[6].cargo if f.size()>6 else []
    pose(f)
    if not conveyor.is_inside_tree():
        actors[0].add_child(conveyor)
    conveyor.update_belt(travel,cargo,meshes)

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_F:
                offset=0.0
                tilt=0.408
                distance=4.9
            KEY_H:
                hud.visible = not hud.visible
            KEY_R: cursor=0.0
            KEY_SPACE: stopped=not stopped
            KEY_ESCAPE: get_tree().quit()
    elif event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
        offset-=event.relative.x*0.007
        tilt=clamp(tilt+event.relative.y*0.006,0.09,1.49)
    elif event is InputEventMouseButton and event.pressed:
        if event.button_index==MOUSE_BUTTON_WHEEL_UP: distance*=0.91
        if event.button_index==MOUSE_BUTTON_WHEEL_DOWN: distance*=1.09
    elif event is InputEventPanGesture:
        offset-=event.delta.x*0.018
        distance+=event.delta.y*0.08
    elif event is InputEventMagnifyGesture:
        distance/=maxf(event.factor,0.01)
    distance=clamp(distance,2.1,19.0)
