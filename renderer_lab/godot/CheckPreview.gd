extends SceneTree

func _initialize():
    call_deferred("exercise")

func exercise():
    var demo=load("res://Preview.tscn").instantiate()
    root.add_child(demo)
    await process_frame
    await process_frame
    var key=InputEventKey.new()
    key.pressed=true
    key.keycode=KEY_SPACE
    demo._unhandled_input(key)
    var motion=InputEventMouseMotion.new()
    motion.button_mask=MOUSE_BUTTON_MASK_LEFT
    motion.relative=Vector2(100,40)
    demo._unhandled_input(motion)
    var zoom=InputEventMagnifyGesture.new()
    zoom.factor=1.25
    demo._unhandled_input(zoom)
    var success=demo.stopped and demo.offset<0.0 and demo.distance<4.9 and demo.actors.size()==43
    key.keycode=KEY_F
    demo._unhandled_input(key)
    success=success and demo.offset==0.0 and demo.distance==4.9
    key.keycode=KEY_R
    demo._unhandled_input(key)
    success=success and demo.cursor==0.0 and demo.preview.size()==750
    key.keycode=KEY_H
    demo._unhandled_input(key)
    success=success and not demo.hud.visible
    print("PREVIEW CHECK ",success)
    quit(0 if success else 1)
