extends "res://Live.gd"

# Exercise the real input path only in the separate test scene.
var checked=false
func after_draw():
    super.after_draw()
    if not first_drawn or checked:
        return
    checked=true
    exercise()

func press(keycode, down=true):
    var key=InputEventKey.new()
    key.keycode=keycode
    key.pressed=down
    _unhandled_input(key)

func exercise():
    await get_tree().create_timer(0.6).timeout
    press(KEY_P)
    await get_tree().create_timer(0.5).timeout
    press(KEY_W)
    await get_tree().create_timer(1.4).timeout
    var start=latest[5][0][1]
    var motion=InputEventPanGesture.new()
    motion.delta=Vector2(35,9)
    _unhandled_input(motion)
    await get_tree().create_timer(0.7).timeout
    var ok=offset!=0 and distance>4.9 and latest[5][0][1]>start
    press(KEY_F)
    ok=ok and offset==0 and distance==4.9
    release_input()
    print("AQUA check ","ok" if ok else "failed")
