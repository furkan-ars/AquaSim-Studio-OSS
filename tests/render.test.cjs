// Drive the real scene scheduler with a synthetic display clock. This measures
// scheduling and interpolation only. Use --frame-test for live WebGL measurements.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');

function display(gl=null){
  let now=0, animate, receive, onResize, target=null, scheduled=0;
  const frames=[], sizes=[], actions=[], sensorRows=[], timers=[];
  const bridge={
    ready: ok=>assert.ok(ok), fps(){},
    frame:{connect:fn=>{receive=fn}}
  };
  const context=vm.createContext({
    innerWidth:800,innerHeight:400,addEventListener(type,fn){if(type==="resize")onResize=fn;},
    qt:{}, QWebChannel:class { constructor(_,register){register({objects:{bridge}})} },
    document:{createElement:()=>({
      getContext:()=>({fillText(){},drawImage(){},
        putImageData(image){sensorRows.push([image.data[0],image.data.at(-320*4)]);},
        createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)})}),
      toBlob(){}
    }),body:{appendChild(){}}},
    setTimeout(fn){timers.push(fn);},clearTimeout(){},
    performance:{now:()=>now},requestAnimationFrame:fn=>{animate=fn;scheduled++;},
    console:{error:console.error,warn(){},log(){}}
  });
  context.window=context;
  function load(file){
    vm.runInContext(fs.readFileSync(path.join(__dirname,'..','web',file),'utf8'),context,{filename:file});
  }
  load('three.min.js');
  context.THREE.WebGLRenderer=class {
    domElement={addEventListener(){}};
    capabilities={isWebGL2:!!gl};
    getContext(){return gl;}
    setSize(w,h){sizes.push([w,h]);actions.push('clear');}
    setRenderTarget(value){target=value;}
    getRenderTarget(){return target;}
    readRenderTargetPixels(buffer,x,y,w,h,pixels){
      assert.equal(buffer.width,320);
      assert.equal(buffer.height,180);
      if(gl){
        assert.equal(pixels,0);
        assert.ok(gl.bound);
      }else for(let i=0;i<h;i++)pixels[i*w*4]=i;
    }
    setViewport(){}
    setScissor(){}
    setScissorTest(){}
    render(scene,cam){actions.push(target?'sensor':(cam.fov===55?'sensor-on-screen':'draw'));}
  };
  context.AquaWorld=()=>s=>frames.push(s);
  load('model.js');
  load('camera.js');
  load('scene.js');
  const base={playing:true,session:0,generation:0,capture:false,camera:'follow',
    trash:[],obstacles:[],cfg:{wave:0},route:[],yaw:0,y:0,t:0,x:0,fpsLimit:60};
  return {frames,sizes,actions,sensorRows,timers,
    get scheduled(){return scheduled;},
    advance(ms,hidden=false){now=ms;context.document.hidden=hidden;},
    resize(w,h){context.innerWidth=w;context.innerHeight=h;onResize();},
    send(s){receive(JSON.stringify({...base,...s}));},
    tick(ms,s){
      now=ms;
      if(s)receive(JSON.stringify({...base,...s}));
      animate(now);
    }
  };
}
test('telemetry can refresh a stalled visible display without forking the RAF loop',()=>{
  const d=display();
  d.tick(10,{});
  const queued=d.scheduled;
  d.advance(60);
  d.send({t:.05});
  assert.equal(d.frames.length,1);
  d.advance(110);
  d.send({t:.1});
  assert.equal(d.frames.length,2);
  assert.equal(d.scheduled,queued);
  d.tick(111);
  assert.equal(d.frames.length,2);
  assert.equal(d.scheduled,queued+1);
  d.advance(220,true);
  d.send({t:.21});
  d.advance(270);
  d.send({t:.26,background:true});
  assert.equal(d.frames.length,2);
  d.send({t:.26,playing:false});
  assert.equal(d.frames.length,3);
  assert.equal(d.frames.at(-1).t,.26);
  assert.equal(d.scheduled,queued+1);
});
test('covered driving keeps the sensor alive and resumes at the latest pose',()=>{
  const d=display();
  d.tick(0,{});
  d.advance(100);
  d.send({t:.1,x:1,capture:true,background:true});
  d.tick(600,{t:.6,x:6,capture:true,background:true});
  assert.equal(d.frames.length,2); // one operator draw and one sensor snapshot
  assert.deepEqual(d.actions.slice(-1),['sensor']);
  const pending=d.scheduled;
  d.advance(650);
  d.send({t:.65,x:6.5,capture:true});
  assert.equal(d.frames.at(-1).x,6.5);
  assert.equal(d.scheduled,pending);
  const count=d.frames.length;
  d.tick(651);
  assert.equal(d.frames.length,count);
});
for(const fpsLimit of [24,30,45,60]){
  test(fpsLimit+' fps setting with 20 Hz data and 120 Hz display',()=>{
    const {tick,frames}=display();
    for(let i=0;i<240;i++){
      const t=i/120;
      tick(t*1000,i%6===0?{t,x:t,fpsLimit}:null);
    }
    assert.ok(Math.abs(frames.length-2*fpsLimit)<=1);
    for(let i=1;i<frames.length;i++){
      assert.ok(frames[i].x>=frames[i-1].x);
      assert.ok(Math.abs(frames[i].x-frames[i].t)<1e-8);
    }
    assert.ok(frames.at(-1).x>1.86);
  });
}
test('shortest turn, pause, idle and generation reset',()=>{
  const {tick,frames}=display();
  tick(0,{yaw:3.13});
  tick(50,{t:.05,x:1,yaw:-3.13});
  tick(90);
  assert.ok(Math.abs(frames.at(-1).yaw)>3.12);
  assert.ok(Math.abs(frames.at(-1).x-.5)<1e-6);
  tick(120,{t:.05,x:1,playing:false});
  assert.equal(frames.at(-1).x,1);
  const count=frames.length;
  tick(500);
  assert.equal(frames.length,count);
  tick(550,{generation:1,x:0});
  assert.equal(frames.at(-1).x,0);
});
test('slow display reduces resolution, 30 FPS mode restores it',()=>{
  const {tick,sizes}=display();
  for(let i=0;i<70;i++)tick(i*50,{t:i/20});
  assert.ok(sizes.at(-1)[0]<800);
  tick(3500,{t:3.5,fpsLimit:30});
  assert.deepEqual(sizes.at(-1),[800,400]);
});

test('adaptive scale never leaves an empty canvas after the frame callback',()=>{
  const d=display();
  for(let i=0;i<80;i++){
    d.tick(i*50,{t:i/20});
    assert.equal(d.actions.at(-1),'draw','canvas cleared at '+i*50+' ms');
  }
  assert.ok(d.sizes.length>1);
});

test('resize and quality updates wait for the next draw, even at 24 FPS',()=>{
  const d=display();
  d.tick(0,{fpsLimit:24});
  d.actions.length=0;
  d.resize(900,600);
  d.resize(960,640);
  d.tick(12);
  assert.deepEqual(d.actions,[]);
  d.tick(45);
  assert.deepEqual(d.actions,['clear','draw']);
  d.actions.length=0;
  d.send({fpsLimit:24,profile:'eco',playing:false});
  assert.deepEqual(d.actions,[]);
  d.tick(70);
  assert.deepEqual(d.actions,['clear','draw']);
  assert.deepEqual(d.sizes.at(-1),[720,480]);
});

test('forward sensor cannot draw over the operator image, including on the map',()=>{
  for(const background of [false,true]){
    const d=display();
    d.tick(0,{});
    d.actions.length=0;
    d.tick(205,{t:.2,background,capture:true});
    assert.deepEqual(d.actions,background?['sensor']:['sensor','draw']);
  }
});

test('sensor output is top-down at the calibration resolution in eco mode',()=>{
  const d=display();
  d.tick(0,{capture:true,profile:'eco'});
  assert.deepEqual(d.sensorRows,[[179,0]]);
});

function gpu(){
  return {
    PIXEL_PACK_BUFFER:1, STREAM_READ:2, SYNC_GPU_COMMANDS_COMPLETE:3,
    WAIT_FAILED:4, TIMEOUT_EXPIRED:5, CONDITION_SATISFIED:6,
    buffers:new Set(), fences:new Set(), ready:false,
    createBuffer(){const b={};this.buffers.add(b);return b;},
    bindBuffer(type,b){this.bound=b;},
    bufferData(type,size){assert.equal(size,320*180*4);},
    fenceSync(){const f={};this.fences.add(f);return f;},
    clientWaitSync(f,flags,timeout){
      assert.equal(timeout,0);
      return this.ready?this.CONDITION_SATISFIED:this.TIMEOUT_EXPIRED;
    },
    isContextLost(){return false;},
    flush(){},
    getBufferSubData(type,start,pixels){
      assert.ok(this.ready && this.buffers.has(this.bound));
      pixels[0]=3;
      pixels[(180-1)*320*4]=7;
    },
    deleteBuffer(b){assert.ok(this.buffers.delete(b));},
    deleteSync(f){assert.ok(this.fences.delete(f));}
  };
}

test('delayed WebGL2 readback does not block operator frames or flip the image',()=>{
  const gl=gpu(),d=display(gl);
  d.tick(0,{capture:true});
  assert.equal(gl.bound,null);
  d.timers.shift()();
  d.tick(50,{capture:true,t:.05});
  assert.deepEqual(d.actions.slice(-2),['draw','draw']);
  assert.deepEqual(d.sensorRows,[]);
  gl.ready=true;
  d.timers.shift()();
  assert.deepEqual(d.sensorRows,[[7,3]]);
  assert.equal(gl.buffers.size+gl.fences.size,0);
});

test('a reset discards pending readback without cancelling the next camera frame',()=>{
  const gl=gpu(),d=display(gl);
  d.tick(0,{capture:true});
  d.tick(30,{capture:true,generation:1});
  assert.equal(gl.buffers.size,2);
  gl.ready=true;
  d.timers.shift()();
  assert.equal(gl.buffers.size,1);
  assert.equal(d.sensorRows.length,0);
  d.timers.shift()();
  assert.equal(gl.buffers.size+gl.fences.size,0);
  assert.equal(d.sensorRows.length,1);
});

test('timed out readback is dropped and the following sensor sample is allowed',()=>{
  const gl=gpu(),d=display(gl);
  d.tick(0,{capture:true});
  d.tick(165,{capture:true,t:.165});
  d.timers.shift()();
  assert.equal(gl.buffers.size+gl.fences.size,0);
  assert.equal(d.sensorRows.length,0);
  d.tick(210,{capture:true,t:.21});
  gl.ready=true;
  d.timers.shift()();
  assert.equal(d.sensorRows.length,1);
});

test('50 Hz manual poses shorten visual delay without predicting beyond physics',()=>{
  const d=display();
  for(let ms=0;ms<=200;ms+=20){
    d.tick(ms,{t:ms/1000,x:ms/1000,fastMotion:true});
  }
  assert.ok(Math.abs(d.frames.at(-1).x-.165)<1e-6);
  d.tick(300);
  assert.equal(d.frames.at(-1).x,.2);
  d.tick(320,{t:0,x:0,playing:false,generation:1});
  assert.equal(d.frames.at(-1).x,0);
});
