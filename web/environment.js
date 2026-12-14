window.AquaWorld = function(scene) {
  const T=THREE,{box,group,cyl,mesh,batch}=AquaShapes;
  const sky=new T.Color(), horizon=new T.Color(), water=new T.Color(), shallows=new T.Color();
  const sun=new T.DirectionalLight(0xfff1d5,2.2);
  sun.position.set(-45,38,-32);
  const ambient=new T.HemisphereLight(0xe1f6ff,0x7397a6,1.75);
  scene.add(sun,ambient);
  scene.fog=new T.FogExp2(horizon,.012);
  // Periodic seeded value noise. Hardware filtering replaces 12 hashes per water pixel.
  const values=new Uint8Array(256*256*4);
  let seed=4281;
  for(let i=0;i<values.length;i+=4){
    seed=seed*16807%2147483647;
    values[i]=Math.floor(256*seed/2147483647);
    values[i+3]=255;
  }
  const texture=new T.DataTexture(values,256,256,T.RGBAFormat);
  texture.wrapS=texture.wrapT=T.RepeatWrapping;
  texture.magFilter=T.LinearFilter;
  texture.minFilter=T.LinearMipmapLinearFilter;
  texture.generateMipmaps=texture.needsUpdate=true;
  const u={
    noiseMap:{value:texture},
    time:{value:0},amplitude:{value:0},sky:{value:sky},horizon:{value:horizon},
    fogDensity:{value:.012},water:{value:water},shallows:{value:shallows},
    waterSize:{value:new T.Vector2()},boat:{value:new T.Vector3()},power:{value:0},
    night:{value:0},pool:{value:0}
  };
  const skyMaterial=new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,uniforms:u,
    vertexShader:`
      varying vec3 v;
      void main(){
        v=position;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      uniform vec3 sky,horizon;
      uniform float night;
      varying vec3 v;
      void main(){
        vec3 d=normalize(v);
        float s=max(0.,dot(d,normalize(vec3(-45.,38.,-32.))));
        vec3 color=mix(horizon,sky,smoothstep(-.05,.72,d.y));
        color+=vec3(1.,.87,.61)*(pow(s,32.)*.45+smoothstep(.9991,.9996,s))*(1.-night*.8);
        gl_FragColor=vec4(color,1.);
        #include <colorspace_fragment>
      }`
  });
  const dome=mesh(scene,new T.SphereGeometry(210,32,16),skyMaterial);
  dome.renderOrder=-5;
  const waterMaterial=new T.ShaderMaterial({
    uniforms:u,
    vertexShader:`
      varying vec3 world;
      uniform float time,amplitude;
      void main(){
        vec3 p=(modelMatrix*vec4(position,1.)).xyz;
        p.y=amplitude*(.55*sin(p.x*2.5+p.z+time*2.)+.32*sin(3.*p.z-time*1.7)+.13*sin(p.x*4.-p.z*3.+time));
        world=p;
        gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);
      }`,
    fragmentShader:`
      varying vec3 world;
      uniform vec3 sky,horizon,water,shallows,boat;
      uniform vec2 waterSize;
      uniform float time,amplitude,fogDensity,power,night,pool;
      uniform sampler2D noiseMap;
      float noise(vec2 p){
        vec2 f=fract(p);
        vec2 uv=floor(p)+f*f*(3.-2.*f);
        return texture2D(noiseMap,(uv+.5)/256.).r;
      }
      void main(){
        vec2 p=world.xz;
        vec3 viewDir=normalize(cameraPosition-world);
        float dist=distance(cameraPosition,world);
        vec2 t=vec2(-.31,.13)*time;
        float a=noise(p*vec2(1.1,3.3)+t);
        float b=noise(p*vec2(3.4,1.4)-t);
        float ripple=noise(p*vec2(5.,13.)+2.*t+a*1.5);
        vec2 slope=vec2(a-.5,b-.5)*(.18+amplitude*1.75)+(ripple-.5)*.13;
        vec3 norm=normalize(vec3(slope.x,1.,slope.y));
        vec3 ray=reflect(-viewDir,norm);
        float fresnel=pow(1.-clamp(dot(viewDir,norm),0.,1.),3.);
        float depth=min(waterSize.x-abs(p.x),waterSize.y-abs(p.y));
        float edge=1.-smoothstep(.0,5.,depth+a-.5);
        vec3 color=mix(water,shallows,.11+.74*edge+.16*a+.06*ripple);
        color*=.84+.24*b+.08*ripple;
        vec2 tiles=abs(fract((p+ray.xz*.15)*2.)-.5);
        color+=pool*.055*smoothstep(.456,.498,max(tiles.x,tiles.y));
        vec3 reflection=mix(horizon,sky,smoothstep(.0,.66,ray.y));
        reflection=mix(reflection,vec3(.045,.13,.14)*(1.-night*.89),1.-smoothstep(.01,.18,ray.y));
        color=mix(color,reflection,.08+.82*fresnel);
        float glint=max(0.,dot(ray,normalize(vec3(-45.,38.,-32.))));
        color+=vec3(1.,.94,.79)*(.18*pow(glint,27.)+1.65*pow(glint,280.))*(1.-night*.87);
        vec2 d=p-boat.xy;
        vec2 local=vec2(dot(d,vec2(cos(boat.z),-sin(boat.z))),dot(d,vec2(sin(boat.z),cos(boat.z))));
        color*=.5+.5*smoothstep(.6,1.45,length(local*vec2(.84,1.13)));
        float aft=-local.x;
        float foam=1.-smoothstep(.018,.12+.038*max(0.,aft),abs(abs(local.y)-(.64+.24*aft+.105*(a-.5))));
        foam*=smoothstep(-.86,-.35,aft)*(1.-smoothstep(.5,4.8,aft));
        float jet=(1.-smoothstep(.02,.32,abs(abs(local.y)-.54)))*smoothstep(.88,1.25,aft)*(1.-smoothstep(1.25,3.75,aft));
        color=mix(color,horizon,clamp((foam+jet)*power*(.18+.77*ripple),0.,.94));
        color=mix(color,horizon,1.-exp(-fogDensity*fogDensity*dist*dist));
        gl_FragColor=vec4(color,1.);
        #include <colorspace_fragment>
      }`
  });
  const calm=new T.PlaneGeometry(1,1,80,54).rotateX(-Math.PI/2);
  const moderate=new T.PlaneGeometry(1,1,144,96).rotateX(-Math.PI/2);
  const rough=new T.PlaneGeometry(1,1,250,170).rotateX(-Math.PI/2);
  const surface=mesh(scene,calm,waterMaterial);
  const coast=group(scene);
  let theme='';
  function build(env) {
    for(const o of [...coast.children]) {coast.remove(o);o.geometry.dispose();}
    let seed=1907;
    function rand(){seed=(seed*16807)%2147483647;return seed/2147483647;}
    const pool=env==='pool',river=env==='river';
    const sx=river?113:30,sz=20;
    u.waterSize.value.set(sx,sz);
    surface.scale.set(sx*2+.14,1,sz*2+.14);
    u.pool.value=pool?1:0;
    const side= (x,z,dx,dz) => {
      box(coast,pool?0xd1e2de:0xbca581,x,-.21,z,dx,.72,dz);
      box(coast,pool?0x8fadb0:0x688559,x,-.15,z,dx-.96,.68,dz-.96);
    };
    for(const s of [-1,1]){
      side(0,s*40,190,40);
      if(!river)side(s*50,0,40,40);
      if(pool){
        box(coast,0x3f95bc,0,.167,s*20.15,60,.04,.24);
        box(coast,0x3f95bc,s*30.15,.167,0,.24,.04,40);
      }
      for(let j=0;j<22;j++){
        const h=3+rand()*13;
        const hill=mesh(coast,new T.DodecahedronGeometry(1,0),j%2?0x5b8280:0x739397,rand()*150-75,-4,s*(47+rand()*25));
        hill.scale.set(16,h+6,13);
        if(!river){
          const cliff=mesh(coast,new T.DodecahedronGeometry(1,0),0x648985,s*(53+rand()*16),-4,rand()*110-55);
          cliff.scale.set(12,h+7,13);
        }
      }
    }
    for(let j=0;j<240;j++){
      const sign=rand()<.5?-1:1, across=river||rand()<.56;
      const inset=(pool?6:1)+rand()*17;
      const x=across?(rand()-.5)*108:sign*(30+inset);
      const z=across?sign*(20+inset):(rand()-.5)*43;
      const h=1.5+rand()*5;
      cyl(coast,0x594939,x,h*.23,z,.10,h*.46,.075,5);
      for(let k=0;k<3;k++)cyl(coast,[0x245f56,0x33725e,0x488363][k],x,h*(.46+.18*k),z,h*(.22-.035*k),h*.42,0,7);
    }
    if(!pool){
      for(let j=0;j<135;j++){
        const x=(rand()-.5)*80,z=(j%2?-1:1)*(20.34+rand()*.72);
        const rock=mesh(coast,new T.DodecahedronGeometry(.25+rand()*.36,0),0x788987,x,.08,z);
        rock.scale.set(1.32,.8,1);
      }
      for(const x of [-14,16]){
        for(let j=0;j<49;j++)box(coast,j%2?0xab815d:0xc3966d,x+(j-24)*.16,.32,-20.9,.151,.15,1.78);
        for(let j=-2;j<=2;j++)for(const z of [-20.14,-21.65]){
          cyl(coast,0x483a31,x+j*1.84,.3,z,.10,1.34);
          cyl(coast,0xf3f1e4,x+j*1.84,.98,z,.11,.12);
        }
      }
    }
    batch(coast);
  }
  return function update(s,camera) {
    const {visibility,environment,wave}=s.cfg;
    if(theme!==environment){build(environment);theme=environment;}
    surface.geometry=!wave?calm:s.profile==='eco'?moderate:rough;
    const night=visibility==='night',fog=visibility==='fog';
    sky.setHex(night?0x07172d:fog?0x93acb9:0x438fcb);
    horizon.setHex(night?0x27425e:fog?0xc3d3da:0xd8f2fa);
    water.setHex(night?0x031f32:environment==='pool'?0x007ba9:0x07526a);
    shallows.setHex(night?0x0a525e:environment==='pool'?0x4cdbea:0x38c0ae);
    sun.intensity=night?.42:fog?1:2.05;
    ambient.intensity=night?.86:1.69;
    scene.fog.color.copy(horizon);
    scene.fog.density=u.fogDensity.value=fog?.069:night?.018:.011;
    u.night.value=night?1:0;
    u.amplitude.value=[.009,.047,.095][wave]||.009;
    u.time.value=s.t;
    u.boat.value.set(s.x,-s.y,s.yaw);
    u.power.value=Math.min(1,Math.abs(s.speed)*.91);
    dome.position.copy(camera.position);
  };
};
