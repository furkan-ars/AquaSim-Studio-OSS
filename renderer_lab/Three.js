'use strict';
new QWebChannel(qt.webChannelTransport,channel=>{
  const bridge=channel.objects.control;
  const T=THREE, scene=new T.Scene(), camera=new T.PerspectiveCamera(55,16/9,.05,360);
  const renderer=new T.WebGLRenderer({antialias:false,powerPreference:'high-performance'});
  renderer.setSize(1280,720,false);
  document.body.appendChild(renderer.domElement);
  const bytes=s=>Uint8Array.from(atob(s),v=>v.charCodeAt(0));
  const noise=new T.DataTexture(bytes(bundle.noise),256,256,T.RGBAFormat);
  noise.wrapS=noise.wrapT=T.RepeatWrapping;
  noise.magFilter=T.LinearFilter;
  noise.minFilter=T.LinearMipmapLinearFilter;
  noise.generateMipmaps=noise.needsUpdate=true;
  const u={noiseMap:{value:noise},eye:{value:camera.position},clockS:{value:0},boat:{value:new T.Vector3()},power:{value:0}};
  const mat={}, shapes={};
  for(const [name,[vertexShader,fragmentShader]] of Object.entries(bundle.shaders))
    mat[name]=new T.ShaderMaterial({vertexShader,fragmentShader,uniforms:u,side:T.DoubleSide});
  for(const [name,[n,m,data]] of Object.entries(bundle.meshes)){
    const buffer=bytes(data).buffer,geo=new T.BufferGeometry();
    for(const [key,start,dim] of [['position',0,3],['normal',12,3],['pigment',24,4]])
      geo.setAttribute(key,new T.BufferAttribute(new Float32Array(buffer,start*n,n*dim),dim));
    geo.setIndex(new T.BufferAttribute(new Uint32Array(buffer,40*n,m),1));
    shapes[name]=geo;
  }
  const add=name=>{const o=new T.Mesh(shapes[name],mat[name]||mat.solid);scene.add(o);return o;};
  ['sky','water','coast'].forEach(add);
  const actors=[],frames=[];
  let latest=null,shot=false,done=false;
  const gl=renderer.getContext(), ext=gl.getExtension('WEBGL_debug_renderer_info');
  const info={method:'Three.js r'+T.REVISION,device:gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER),size:[gl.drawingBufferWidth,gl.drawingBufferHeight]};
  bridge.frame.connect(raw=>{
    const f=JSON.parse(raw);
    if(f[0]===-3){
      if(!done){
        done=true;
        renderer.render(scene,camera);
        bridge.image(renderer.domElement.toDataURL());
        bridge.finish(JSON.stringify({info,frames}));
      }
      return;
    }
    latest=f;
    if(f[0]===-2)shot=true;
    const [x,y,z,a,b,c]=f[3];
    camera.position.set(x,y,z);camera.lookAt(a,b,c);
    u.clockS.value=f[2];u.power.value=f[4];
    const ship=f[5][0];u.boat.value.set(ship[1],ship[3],ship[4]);
    f[5].forEach(([key,x,y,z,yaw,s],i)=>{
      const obj=actors[i]??(actors[i]=add(key));
      obj.position.set(x,y,z);obj.rotation.y=yaw;obj.scale.setScalar(s);
    });
  });
  function draw(){
    if(done)return;
    if(latest){
      renderer.render(scene,camera);
      if(latest[0]>=0)frames.push([performance.timeOrigin+performance.now(),latest[0],latest[1]]);
      if(shot){shot=false;bridge.image(renderer.domElement.toDataURL());}
    }
    requestAnimationFrame(draw);
  }
  bridge.ready();
  requestAnimationFrame(draw);
});
