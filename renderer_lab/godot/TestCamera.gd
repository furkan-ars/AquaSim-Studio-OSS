extends SceneTree

# Run with godot --headless --path renderer_lab/godot --script res://TestCamera.gd
const Rig = preload("res://CameraRig.gd")
var ship = ["hull",0.0,0.0,0.0,0.0]
var c = [0.0,0.4,5.0,"follow",false,60.0,120.0,"world",0.0,0.0]
var failures = 0

func check(ok, description):
    if not ok:
        failures+=1
        push_error(description)

func _init():
    var rig=Rig.new()
    var dt=1.0/60
    rig.update(ship,c,0,dt)
    c[0]=1.0
    c[2]=10.0
    rig.update(ship,c,0,dt)
    check(rig.angle>0 and rig.angle<1 and rig.radius>5 and rig.radius<10,"input should ease")
    for i in 45:
        rig.update(ship,c,0,dt)
    check(abs(rig.angle-1)<.001 and abs(rig.radius-10)<.001,"stationary vessel convergence")
    c[0]=0.
    c[2]=5.
    rig.update(ship,c,1,dt)
    check(rig.angle>.95,"follow should not snap")
    for i in 30:
        ship[4]+=.01
        rig.update(ship,c,1,dt)
    check(abs(rig.angle-ship[4])<.0001,"follow moving heading")
    rig.max_step=0
    for mode in ["belt","top","fixed","free","fpv","orbit","follow"]:
        c[3]=mode
        for i in 34:
            var view=rig.update(ship,c,1,dt)
            check(view.all(func(v):return is_finite(v)),mode+" invalid view")
        if mode in ["orbit","free","fixed"]:
            var before=rig.angle
            ship[4]+=.23
            rig.update(ship,c,1,dt)
            check(abs(rig.angle-before)<.001,mode+" should be world fixed")
    check(rig.max_step<.21,"mode step exceeds 12 degrees")
    c[4]=true
    for i in 35:
        ship[4]+=.008
        rig.update(ship,c,1,dt)
    check(abs(abs(wrapf(rig.angle-ship[4],-PI,PI))-PI)<.001,"look behind")
    check(rig.max_step<.23,"rear camera turn discontinuity")
    c[4]=false
    for i in 8:
        rig.update(ship,c,1,dt)
    c[3]="belt"
    var before=rig.angle
    rig.update(ship,c,1,dt)
    check(abs(wrapf(rig.angle-before,-PI,PI))<.05,"interruption jump")
    c[6]=0.
    c[3]="follow"
    ship[4]=PI-.01
    rig.update(ship,c,2,dt)
    check(abs(rig.angle-ship[4])<.0001,"smoothing off")
    c[6]=120.
    rig.max_step=0
    ship[4]=-PI+.01
    rig.update(ship,c,2,dt)
    check(abs(rig.max_step-.02)<.00001,"heading wrap")
    rig.max_step=0
    c[0]=PI-.05
    c[2]=55.
    rig.update(ship,c,2,.05)
    check(rig.max_step<=.22001 and rig.radius<6,"coalesced input spike")
    for i in 60:
        rig.update(ship,c,2,dt)
    check(abs(wrapf(rig.angle-ship[4]-c[0],-PI,PI))<.001,"large input convergence")
    print("CAMERA TEST failures=",failures)
    quit(int(failures>0))
