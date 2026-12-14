(() => {
  'use strict';
  const T=THREE,{group,box,cyl,mesh,batch,vessel}=AquaShapes;
  const pi=Math.PI;
  function obstacle(moving) {
    const g=new T.Group();
    const white=0xf5f5ec, dark=0x172938;
    if (moving) {
      cyl(g,dark,0,.03,0,.72,.24,1,8).scale.z=.49;
      cyl(g,white,0,.21,0,1,.14,.94,8).scale.z=.49;
      box(g,0x117bb5,-.24,.33,0,.92,.18,.65);
      box(g,0x213b4c,-.24,.52,0,.79,.23,.60);
      box(g,white,-.24,.673,0,.95,.08,.72);
      for(const x of [-.59,-.22,.12]) for(const z of [-.30,.30])box(g,white,x,.51,z,.04,.23,.04);
      cyl(g,dark,-.43,.85,0,.024,.33);
      cyl(g,white,-.43,1,0,.059,.067);
      box(g,dark,-.93,.1,0,.16,.4,.27);
    } else {
      const red=0xe80000;
      cyl(g,dark,0,.04,0,.97,.14,1,24);
      cyl(g,red,0,.22,0,.99,.24,.79,24);
      cyl(g,white,0,.37,0,.77,.06,.72,24);
      cyl(g,red,0,.58,0,.52,.38,.37);
      cyl(g,white,0,.89,0,.36,.24,.29);
      cyl(g,red,0,1.08,0,.28,.16,.23);
      cyl(g,dark,0,1.21,0,.13,.11);
      cyl(g,new T.MeshBasicMaterial({color:0xff2828}),0,1.33,0,.072,.15);
    }
    batch(g);
    return g;
  }
  function debris(bottle) {
    const g=new T.Group(), color=new T.MeshBasicMaterial({color:bottle?0xff6200:0xff00c0});
    if (bottle) {
      cyl(g,color,0,-.04,0,.077,.29);
      cyl(g,color,0,.132,0,.077,.054,.031);
      cyl(g,0xf7f7ef,0,.176,0,.034,.04);
    } else {
      cyl(g,color,0,0,0,.072,.166);
      for(const s of [-1,1])cyl(g,0xc1d0cf,0,s*.086,0,.071,.01);
    }
    batch(g);
    return g;
  }
  function instances(scene,model,max) {
    const items=model.children.map(p=>{
      const obj=new T.InstancedMesh(p.geometry,p.material,max);
      obj.frustumCulled=false;
      obj.instanceMatrix.setUsage(T.DynamicDrawUsage);
      scene.add(obj);
      return obj;
    });
    let n=0;
    return {
      push(o){
        if(n>=max) return;
        o.updateMatrix();
        for(const part of items) part.setMatrixAt(n,o.matrix);
        n++;
      },
      flush(){
        for(const part of items){part.count=n;part.instanceMatrix.needsUpdate=true;}
        n=0;
      }
    };
  }
  function navigation(scene) {
    const g=group(scene);
    const line=new T.Line(new T.BufferGeometry(),new T.LineDashedMaterial({
      color:0x94ffff,dashSize:.52,gapSize:.27,transparent:true,opacity:.89
    }));
    g.add(line);
    const marker=mesh(g,new T.RingGeometry(.31,.4,36).rotateX(-pi/2),new T.MeshBasicMaterial({color:0x5affd9,side:T.DoubleSide}));
    const target=cyl(g,new T.MeshBasicMaterial({color:0x65ffe3,transparent:true,opacity:.48}),0,0,0,.032,1.26);
    let prev='';
    return {g,update(s){
      const points=s.route.length?s.route:(s.mode==='manual'?s.waypoints:[]);
      const current=s.target||points[0];
      marker.visible=target.visible=!!current;
      if(current){
        marker.position.set(current[0],.128,-current[1]);
        target.position.set(current[0],.74,-current[1]);
      }
      const key=JSON.stringify(points);
      if(key!==prev){
        line.geometry.dispose();
        line.geometry=new T.BufferGeometry().setFromPoints([new T.Vector3(),...points.map(([x,y])=>new T.Vector3(x,.107,-y))]);
        line.frustumCulled=false;
        if(points.length){
          line.computeLineDistances();
        }
        prev=key;
      }
      line.visible=points.length>0;
      if(line.visible){
        const attr=line.geometry.attributes.position;
        attr.setXYZ(0,s.x,.107,-s.y);
        attr.needsUpdate=true;
        const d=line.geometry.attributes.lineDistance;
        d.setX(0,d.getX(1)-Math.hypot(s.x-points[0][0],s.y-points[0][1]));
        d.needsUpdate=true;
      }
    }};
  }
  function init(bridge){
    const renderer=new T.WebGLRenderer({antialias:true,alpha:false,powerPreference:'high-performance'});
    const canvas=renderer.domElement;
    document.body.appendChild(canvas);
    canvas.addEventListener('webglcontextlost',ev=>{ev.preventDefault();bridge.ready(false);});
    canvas.addEventListener('webglcontextrestored',()=>location.reload());
    const scene=new T.Scene(),world=AquaWorld(scene);
    const operator=AquaCamera(canvas,bridge,()=>{dirty=true;});
    const fpv=new T.PerspectiveCamera(55,320/180,.045,300);
    const capture=document.createElement('canvas');
    capture.width=320;capture.height=180;
    const ctx=capture.getContext('2d',{alpha:false});
    // The sensor must never clear, scissor or draw into the operator's canvas.
    const sensorTarget=new T.WebGLRenderTarget(capture.width,capture.height,{
      colorSpace:T.SRGBColorSpace,samples:4
    });
    const sensorPixels=new Uint8Array(capture.width*capture.height*4);
    const sensorImage=ctx.createImageData(capture.width,capture.height);
    let encoding=0,captureId=0;
    // One GPU transfer at a time. Readback must not stall the next operator frame.
    const gl=renderer.capabilities?.isWebGL2 ? renderer.getContext() : null;
    const robot=vessel(scene),nav=navigation(scene);
    const cargo=debris(true);
    robot.g.add(cargo);
    cargo.rotation.x=pi/2;
    const cans=instances(scene,debris(false),128),bottles=instances(scene,debris(true),128);
    const boats=instances(scene,obstacle(true),32),buoys=instances(scene,obstacle(false),32);
    const temp=new T.Object3D();
    let s=null,lastTime=0,phase=0,dirty=true;
    let width,height,scale=1,resizePending=true;
    const profiles={
      eco:{ceiling:.75,floor:.5,pixels:720*480},
      balanced:{ceiling:1,floor:.6875,pixels:1440*900},
      quality:{ceiling:1,floor:1,pixels:2560*1440}
    };
    let profile=profiles.balanced;
    function resize(){
      // setSize destroys the current drawing buffer. Keep the last complete
      // frame visible until the next presentation, even at a low frame cap.
      resizePending=true;
      dirty=true;
    }
    function applySize(){
      const w=Math.max(1,innerWidth),h=Math.max(1,innerHeight);
      const factor=Math.min(scale,Math.sqrt(profile.pixels/(w*h)));
      const nextWidth=Math.max(320,Math.round(w*factor)),nextHeight=Math.max(180,Math.round(h*factor));
      if(width!==nextWidth||height!==nextHeight){
        width=nextWidth;height=nextHeight;
        renderer.setSize(width,height,false);
      }
      operator.resize(w/h);
      resizePending=false;
    }
    window.addEventListener('resize',resize);
    function updateObjects() {
      const t=s.t, wave=[.009,.047,.095][s.cfg.wave]||.009;
      const bob=(x,z)=>wave*(.55*Math.sin(x*2.5+z+t*2)+.32*Math.sin(3*z-t*1.7)+.13*Math.sin(x*4-z*3+t));
      phase=(phase+Math.max(0,t-lastTime)*(s.belt?s.cfg.belt_speed||.6:0)/1.14)%1;
      if(t<lastTime)phase=0;
      lastTime=t;
      robot.g.position.set(s.x,bob(s.x,-s.y)*.59,-s.y);
      robot.g.scale.set(1.23,1.3,1.46);
      robot.g.rotation.set(wave*.55*Math.cos(t*1.61),s.yaw,wave*.41*Math.sin(t*1.82),'YXZ');
      robot.animate(t,phase);
      cargo.visible=!!s.belt_load;
      cargo.position.set(.736-.84*phase,.101+.36*phase,0);
      for(const o of s.trash){
        const bottle=o.kind==='bottle';
        temp.position.set(o.x,.08+bob(o.x,-o.y),-o.y);
        temp.rotation.set(.13*Math.sin(t+o.id),o.id*11+.16*Math.sin(.7*t),bottle?1.54:.12,'YXZ');
        temp.scale.setScalar(1);
        (bottle?bottles:cans).push(temp);
      }
      for(const o of s.obstacles){
        const moving=o.vx||o.vy;
        temp.position.set(o.x,bob(o.x,-o.y),-o.y);
        temp.rotation.set(.024*Math.sin(t+o.x),Math.atan2(o.vy,o.vx),.018*Math.cos(t+o.y),'YXZ');
        temp.scale.setScalar(o.r);
        (moving?boats:buoys).push(temp);
      }
      for(const batch of [bottles,cans,buoys,boats])batch.flush();
      nav.update(s);
    }
    function setFPV(cam){
      const x=Math.cos(s.yaw),z=-Math.sin(s.yaw);
      cam.position.set(s.x+x*.12,.84,-s.y+z*.12);
      cam.lookAt(cam.position.x+x,.84-Math.tan(14*pi/180),cam.position.z+z);
    }
    // Queue JPEG encoding outside the animation callback. Never buffer stale frames.
    function snapshot(){
      setFPV(fpv);
      world(s,fpv);
      robot.g.visible=nav.g.visible=false;
      const previousTarget=renderer.getRenderTarget();
      try{
        renderer.setRenderTarget(sensorTarget);
        renderer.render(scene,fpv);
      }finally{
        renderer.setRenderTarget(previousTarget);
      }
      const token=++captureId;
      encoding=token;
      const generation=s.generation,stamp=s.t;
      const {width:w,height:h}=capture;
      // Each transfer owns its buffer until its fence completes. A reset can
      // launch a new generation while the previous readback is still pending.
      const pack=gl?.createBuffer();
      if(!pack){
        renderer.readRenderTargetPixels(sensorTarget,0,0,w,h,sensorPixels);
        encode(token,generation,stamp);
        return;
      }
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER,pack);
      try{
        gl.bufferData(gl.PIXEL_PACK_BUFFER,sensorPixels.byteLength,gl.STREAM_READ);
        // Three r160 resolves multisampling and forwards byte offset 0 to readPixels.
        renderer.readRenderTargetPixels(sensorTarget,0,0,w,h,0);
      }catch(err){
        gl.deleteBuffer(pack);
        throw err;
      }finally{
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER,null);
      }
      const fence=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
      gl.flush();
      const expires=performance.now()+150;
      function collect(){
        const valid=encoding===token && performance.now()<expires && !gl.isContextLost();
        const status=valid && fence ? gl.clientWaitSync(fence,0,0) : gl.WAIT_FAILED;
        if(status===gl.TIMEOUT_EXPIRED){
          setTimeout(collect,4);
          return;
        }
        if(fence)gl.deleteSync(fence);
        if(status===gl.WAIT_FAILED){
          gl.deleteBuffer(pack);
          if(encoding===token)encoding=0;
          return;
        }
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER,pack);
        try{
          gl.getBufferSubData(gl.PIXEL_PACK_BUFFER,0,sensorPixels);
        }finally{
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER,null);
          gl.deleteBuffer(pack);
        }
        encode(token,generation,stamp);
      }
      setTimeout(collect,5);
    }
    function encode(token,generation,stamp){
      const {width:w,height:h}=capture;
      // WebGL starts at the bottom row. OpenCV expects the top row first.
      const stride=w*4;
      for(let row=0;row<h;row++){
        sensorImage.data.set(sensorPixels.subarray(row*stride,(row+1)*stride),(h-1-row)*stride);
      }
      ctx.putImageData(sensorImage,0,0);
      function send(url){
        if(bridge.cameraSample)bridge.cameraSample(url,stamp,generation);
        else bridge.cameraFrame(url);
      }
      // Chromium can defer blob encoding under load. Keep the sensor fresh in that case.
      const deadline=setTimeout(()=>{
        if(encoding!==token)return;
        encoding=0;
        if(destination.capture&&destination.generation===generation)
          send(capture.toDataURL('image/jpeg',.91));
      },150);
      capture.toBlob(blob=>{
        if(!blob||encoding!==token)return;
        const reader=new FileReader();
        reader.onloadend=()=>{
          if(encoding!==token)return;
          clearTimeout(deadline);
          encoding=0;
          if(reader.result&&destination.capture&&destination.generation===generation)
            send(reader.result);
        };
        reader.readAsDataURL(blob);
      },'image/jpeg',.91);
    }
    // The physics clock remains authoritative. Reset interpolation on jumps.
    // Consume a short timeline at display cadence instead of restarting a
    // tween at every 40/60 ms publication. Never extrapolate past the engine.
    let destination=null, timeline=[], origin=0, cursor=0, received=0;
    let cachedSource=null,previous=new Map();
    let nextDraw=0,nextCapture=0,frames=0,start=performance.now(),slow=0,fast=0;
    let lastRAF=null,lastPresented=0;
    function receive(json){
      const next=JSON.parse(json);
      const resuming=destination?.background && !next.background;
      if(next.background&&timings.length&&bridge.renderTiming){
        bridge.renderTiming(JSON.stringify(timings.splice(0)));
      }
      if(![24,30,45,60].includes(next.fpsLimit))next.fpsLimit=30;
      if(!Object.hasOwn(profiles,next.profile))next.profile='balanced';
      if(!destination||next.generation!==destination.generation||next.capture!==destination.capture){
        encoding=0;
        nextCapture=0;
      }
      const dt=destination?(next.t-destination.t)*1000:0;
      const continuous=!resuming&&s&&next.playing&&destination.playing&&
        next.session===destination.session&&destination.generation===next.generation;
      if(!destination||next.fpsLimit!==destination.fpsLimit||next.playing!==destination.playing||
        next.profile!==destination.profile||next.background!==destination.background){
        nextDraw=frames=slow=fast=0;
        lastPresented=0;
        start=performance.now();
        profile=profiles[next.profile];
        scale=profile.ceiling;
        resize();
      }
      const now=performance.now();
      if(!continuous||dt<0||dt>150||(next.session&&dt>0&&now-received>350)){
        timeline=[next];
        cursor=next.t;
        origin=now-next.t*1000;
      }else if(dt>0){
        timeline.push(next);
        if(timeline.length>8)timeline.shift();
        // Track gradual clock drift while filtering variations in message latency.
        const error=now-next.t*1000-origin;
        origin+=Math.abs(error)>140?error:error*.1;
      }else{
        timeline[timeline.length-1]=next;
      }
      received=now;
      destination=next;
      dirty=!next.background;
      // Repaint from the current pose as soon as the window returns. RAF may
      // still be throttled, even with a paused simulation and no more messages.
      if(resuming&&!document.hidden){
        render(now,true);
        return;
      }
      // When a visible WebEngine surface temporarily stops issuing RAF callbacks,
      // let fresh telemetry present frames. Never schedule a second RAF chain.
      if(next.playing&&!next.background&&!document.hidden&&lastRAF!==null&&now-lastRAF>50){
        render(now,true);
      }
      // Hidden Chromium pages may suspend RAF. Incoming 20 Hz physics samples
      // drive sensor-only frames independently of the display camera and cap.
      if(next.background&&next.capture&&!encoding&&now+1>=nextCapture){
        try{
          s=next;
          nextCapture=Math.max(nextCapture+200,now+160);
          updateObjects();
          snapshot();
        }catch(e){console.error(e.stack);bridge.ready(false);}
      }
    }
    function sample(now){
      if(timeline.length<2)return destination;
      const rate=destination.rate;
      // Manual driving has a pose every 20 ms, independent of panel/record cadence.
      const lag=destination.fastMotion?35:65;
      const time=destination.session?destination.t+(now-received-65)*rate/1000:(now-origin-lag)/1000;
      cursor=T.MathUtils.clamp(time,Math.max(cursor,timeline[0].t),destination.t);
      while(timeline.length>1&&timeline[1].t<=cursor)timeline.shift();
      if(timeline.length<2)return destination;
      dirty=true;
      const [source,end]=timeline;
      if(source!==cachedSource){
        previous=new Map(source.trash.map(o=>[o.id,o]));
        cachedSource=source;
      }
      const k=(cursor-source.t)/(end.t-source.t);
      const lerp=(a,b)=>a+(b-a)*k;
      const position=(a,b)=>({...b,x:lerp(a.x,b.x),y:lerp(a.y,b.y)});
      const delta=end.yaw-source.yaw;
      return {...position(source,end),camera:destination.camera,cameraSettings:destination.cameraSettings,rear:destination.rear,capture:destination.capture,profile:destination.profile,t:lerp(source.t,end.t),
        yaw:source.yaw+k*Math.atan2(Math.sin(delta),Math.cos(delta)),
        trash:end.trash.map(o=>position(previous.get(o.id)||o,o)),
        obstacles:end.obstacles.map((o,i)=>position(source.obstacles[i]||o,o))};
    }
    function adapt(fps){
      if(!destination?.playing||destination.background||document.hidden||profile===profiles.quality)return;
      const target=destination.fpsLimit;
      slow=fps<target*.86?slow+1:0;
      fast=fps>target*.963?fast+1:0;
      const next=slow>=2?Math.max(profile.floor,scale-.125):
        fast>=7?Math.min(profile.ceiling,scale+.0625):scale;
      if(next!==scale){scale=next;resize();slow=fast=0;}
    }
    // Only the standalone benchmark registers this callback. Use a batch,
    // never send one QWebChannel message per rendered frame.
    const timings=[];
    function render(now,fromTelemetry=false){
      const entered=performance.now(),rafGap=entered-lastRAF;
      if(!fromTelemetry)lastRAF=entered;
      try{
        if(destination&&!destination.background&&dirty&&now+1>=nextDraw){
          const interval=1000/destination.fpsLimit;
          nextDraw=Math.max(nextDraw,now-interval*.85)+interval;
          dirty=false;
          // Use the display timestamp so variable callback costs do not shake the pose.
          s=sample(now);
          updateObjects();
          if(s.capture&&!encoding&&now+1>=nextCapture){
            nextCapture=Math.max(nextCapture+200,now+160);
            snapshot();
          }
          if(resizePending)applySize();
          const cam=operator.view(s);
          robot.g.visible=nav.g.visible=s.camera!=='fpv'&&!s.rear;
          world(s,cam);
          renderer.render(scene,cam);
          frames++;
          if(bridge.renderTiming){
            const done=performance.now();
            if(bridge.renderGap&&destination.playing&&lastPresented&&done-lastPresented>100){
              bridge.renderGap(JSON.stringify({gap:done-lastPresented,t:s.t,
                cost:done-entered,rafGap,fromTelemetry,age:entered-received,hidden:document.hidden}));
            }
            lastPresented=done;
            // Use a common clock for correlation with native exposure events.
            timings.push(performance.timeOrigin+done);
            if(timings.length===12)bridge.renderTiming(JSON.stringify(timings.splice(0)));
          }
        }
        if(!destination?.background&&now-start>=1000){
          const fps=frames*1000/(now-start);
          bridge.fps(fps);
          adapt(fps);
          start=now;frames=0;
        }
        if(!fromTelemetry)requestAnimationFrame(render);
      }catch(e){console.error(e.stack);bridge.ready(false);}
    }
    bridge.frame.connect(receive);
    requestAnimationFrame(render);
    bridge.ready(true);
  }
  new QWebChannel(qt.webChannelTransport,channel=>{
    const bridge=channel.objects.bridge;
    try{init(bridge);}catch(e){console.error(e.stack);bridge.ready(false);}
  });
})();
