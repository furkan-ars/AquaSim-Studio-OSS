const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');

function camera(){
  const canvas={setPointerCapture(){}};
  let now=0,follow=0;
  const ctx=vm.createContext({performance:{now:()=>now},innerHeight:600,console:{warn(){}}});
  ctx.window=ctx;
  for (const name of ['three.min.js','camera.js'])
    vm.runInContext(fs.readFileSync(path.join(__dirname,'../web',name),'utf8'),ctx);
  const operator=ctx.AquaCamera(canvas,{returnFollow(){follow++;}},()=>{});
  operator.resize(1.6);
  const state={camera:'follow',x:0,y:0,yaw:0,cameraSettings:{smoothing:0}};
  function render(delta=16){
    now+=delta;
    return operator.view(state).position.clone();
  }
  return {canvas,state,render,gesture:ctx.aquaGesture,follow:()=>follow};
}

test('moving vessel remains the centre of orbit, pinch and follow transition',()=>{
  const {canvas,state,render,gesture,follow}=camera();
  const start=render();
  canvas.onwheel({deltaMode:0,deltaX:140,deltaY:4,preventDefault(){}});
  state.x=1;
  const rotated=render();
  assert.ok(Math.abs(rotated.z)>2);
  gesture('zoom',-.7,0);
  state.x=2;
  const zoomed=render();
  assert.ok(Math.abs(zoomed.z)>Math.abs(rotated.z));
  canvas.ondblclick();
  assert.equal(follow(),1);
  gesture('reset',0,0);
  const halfway=render(300);
  assert.ok(Math.abs(halfway.z)>.05);
  state.x=4;
  const end=render(301);
  assert.ok(Math.abs(end.x-start.x-4)<1e-6);
  assert.ok(Math.abs(end.z)<1e-6);
});

test('camera orientation is selectable independently of autonomous heading',()=>{
  const {state,render,gesture}=camera();
  state.camera='orbit';
  state.cameraSettings.relative='world';
  const initial=render();
  state.yaw=Math.PI/2;
  assert.ok(initial.distanceTo(render())<1e-6);
  state.cameraSettings.relative='vessel';
  render();
  state.yaw=Math.PI;
  assert.ok(initial.distanceTo(render())>4);
  for(const amount of [-100,100]){
    for(let i=0;i<8;i++)gesture('zoom',amount,0);
    const p=render();
    assert.ok(Math.abs(Math.hypot(p.x,p.y-.32,p.z)-(amount<0?60:1.5))<1e-6);
  }
});
