// Operator cameras are independent of the calibrated sensor in scene.js.
window.AquaCamera = function(canvas,bridge,redraw) {
  const T=THREE,clamp=T.MathUtils.clamp,rad=Math.PI/180;
  const perspective=new T.PerspectiveCamera(60,1,.045,320);
  const top=new T.OrthographicCamera(-32,32,22,-22,.1,300);
  const wrap=x=>Math.atan2(Math.sin(x),Math.cos(x));
  let mode,drag,pose,goal,current,returning,last=0,idle=null;
  let cfg={distance:5,pitch:25,fov:60,sensitivity:100,smoothing:120};
  function home(name){
    const base={yaw:0,pitch:cfg.pitch*rad,r:cfg.distance,panX:0,panZ:0,zoom:1};
    switch(name){
      case 'fpv':return {...base,pitch:-14*rad};
      case 'fixed':return {...base,yaw:Math.PI/2,pitch:.70,r:36};
      case 'free':return {...base,yaw:pose.yaw,panX:pose.x,panZ:-pose.y};
      case 'orbit':return {...base,yaw:cfg.relative==='vessel'?0:pose.yaw};
      default:return base;
    }
  }
  function followsYaw(){
    return mode==='follow'||mode==='fpv'||(mode==='orbit'&&cfg.relative==='vessel');
  }
  function select(s){
    pose=s;
    const old=cfg;
    cfg={...cfg,...s.cameraSettings};
    if(mode!==s.camera){
      drag=null;
      mode=s.camera;
      goal=home(mode);current={...goal};
    }else{
      if(cfg.distance!==old.distance)goal.r=cfg.distance;
      if(cfg.pitch!==old.pitch)goal.pitch=cfg.pitch*rad;
      if(mode==='orbit'&&cfg.relative!==old.relative){
        const offset=followsYaw()?-s.yaw:s.yaw;
        current.yaw+=offset;
        goal.yaw+=offset;
      }
    }
  }
  function resize(aspect){
    perspective.aspect=aspect;
    perspective.updateProjectionMatrix();
    top.right=Math.max(32,22*aspect);top.left=-top.right;
    top.top=top.right/aspect;top.bottom=-top.top;
    top.updateProjectionMatrix();
  }
  function reset(){
    if(!pose)return;
    const d=perspective.position.clone().sub(new T.Vector3(pose.x,.32,-pose.y));
    const r=clamp(d.length(),1.5,60);
    const start={yaw:wrap(Math.atan2(d.z,-d.x)-pose.yaw),pitch:Math.asin(clamp(d.y/r,.053,.9998)),r};
    if(mode==='top')Object.assign(start,{yaw:0,pitch:89*rad,r:42/top.zoom});
    if(mode==='fpv')Object.assign(start,{yaw:0,pitch:8*rad,r:1.5});
    returning={time:performance.now(),start};
    goal=home('follow');
    drag=null;
    redraw();
  }
  function gesture(kind,x=0,y=0){
    if(!Number.isFinite(x)||!Number.isFinite(y))return;
    if(kind==='reset'){reset();return;}
    if(!mode)return;
    if(returning){goal={...current};returning=null;}
    const a=goal,sens=cfg.sensitivity*.01;
    if(kind==='zoom'){
      const factor=Math.exp(clamp(x*sens,-2,2));
      if(mode==='top'||mode==='fpv')a.zoom=clamp(a.zoom*factor,.6,mode==='top'?23:4);
      else a.r=clamp(a.r/factor,1.5,60);
    }else{
      x*=sens*(cfg.reverseX?-1:1);y*=sens*(cfg.reverseY?-1:1);
      if(kind==='rotate')a.yaw-=x*rad;
      else if((kind==='pan'&&mode!=='fpv')||(kind==='orbit'&&mode==='top')){
        const ppm=(mode==='top'?top.top*2/a.zoom:a.r*.98)/Math.max(1,innerHeight);
        const angle=mode==='top'?a.yaw+Math.PI/2:a.yaw+(followsYaw()?pose.yaw:0);
        const cos=Math.cos(angle),sin=Math.sin(angle);
        const relative=mode==='orbit'||mode==='follow';
        a.panX=clamp(a.panX+ppm*(cos*y-sin*x),relative?-4:-30,relative?4:30);
        a.panZ=clamp(a.panZ-ppm*(sin*y+cos*x),relative?-4:-20,relative?4:20);
      }else if(kind==='orbit'||kind==='pan'){
        a.yaw+=x*.007;
        a.pitch=mode==='fpv'?clamp(a.pitch+y*.006,-1.49,1.49):clamp(a.pitch+y*.006,3*rad,89*rad);
      }else return;
    }
    a.yaw=wrap(a.yaw);
    if(idle!==null)clearTimeout(idle);
    if(cfg.autoCenter&&mode==='follow')idle=setTimeout(()=>{if(cfg.autoCenter&&mode==='follow'&&!drag)reset();},3000);
    redraw();
  }
  function step(now){
    const weight=cfg.smoothing?1-Math.exp(-Math.max(1,now-last)*4/cfg.smoothing):1;
    last=now;
    if(returning){
      const t=clamp((now-returning.time)/600,0,1),k=t*t*(3-2*t);
      current=home('follow');
      for(const [key,v] of Object.entries(returning.start))current[key]=v+(current[key]-v)*k;
      if(t===1){returning=null;goal={...current};}else redraw();
    }else{
      for(const key of Object.keys(goal)){
        const diff=key==='yaw'?wrap(goal[key]-current[key]):goal[key]-current[key];
        if(Math.abs(diff)<.0001||weight===1)current[key]=goal[key];
        else{current[key]+=diff*weight;redraw();}
      }
    }
    return current;
  }
  function view(s){
    select(s);
    const a=step(performance.now());
    if(mode==='top'&&!s.rear){
      top.position.set(a.panX,48,a.panZ);
      top.up.set(-Math.sin(a.yaw),0,-Math.cos(a.yaw));
      top.lookAt(a.panX,0,a.panZ);
      if(top.zoom!==a.zoom){top.zoom=a.zoom;top.updateProjectionMatrix();}
      return top;
    }
    const cam=perspective;
    const fov=mode==='fpv'?clamp(cfg.fov/a.zoom,15,110):cfg.fov;
    if(cam.fov!==fov){cam.fov=fov;cam.updateProjectionMatrix();}
    if(mode==='fpv'||s.rear){
      const heading=s.yaw+(s.rear?Math.PI:a.yaw);
      cam.position.set(s.x+Math.cos(s.yaw)*.12,.84,-s.y-Math.sin(s.yaw)*.12);
      cam.lookAt(cam.position.x+Math.cos(heading),.84+Math.tan(s.rear?-.16:a.pitch),cam.position.z-Math.sin(heading));
    }else{
      const follows=mode==='orbit'||mode==='follow';
      const angle=a.yaw+(followsYaw()?s.yaw:0);
      const x=a.panX+(follows?s.x:0),z=a.panZ-(follows?s.y:0);
      const r=a.r*Math.cos(a.pitch);
      cam.position.set(x-r*Math.cos(angle),.32+a.r*Math.sin(a.pitch),z+r*Math.sin(angle));
      cam.lookAt(x,.32,z);
    }
    return cam;
  }
  canvas.onpointerdown=e=>{
    if(drag||e.isPrimary===false)return;
    drag=e;
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointerup=canvas.onlostpointercapture=canvas.onpointercancel=()=>drag=null;
  canvas.onpointermove=e=>{
    if(!drag||drag.pointerId!==e.pointerId)return;
    gesture(e.shiftKey||(e.buttons&6)?'pan':'orbit',e.clientX-drag.clientX,e.clientY-drag.clientY);
    drag=e;
  };
  canvas.oncontextmenu=e=>e.preventDefault();
  canvas.ondblclick=()=>bridge.returnFollow?bridge.returnFollow():reset();
  canvas.onwheel=e=>{
    e.preventDefault();
    const dx=e.deltaX||0,dy=e.deltaY||0;
    const multiplier=e.deltaMode===1?16:e.deltaMode===2?innerHeight:1;
    if(e.ctrlKey||e.metaKey)gesture('zoom',-dy*multiplier*.009);
    else if(e.shiftKey)gesture('pan',-dx*multiplier,-dy*multiplier);
    else if(e.deltaMode===0&&(dx!==0||Math.abs(dy)<48))gesture(mode==='top'?'pan':'orbit',-dx,-dy);
    else gesture('zoom',-dy*multiplier*.0017);
  };
  bridge.gesture?.connect(gesture);
  window.aquaGesture=gesture;
  return {resize,view};
};
