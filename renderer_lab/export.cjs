// Bake the actual Studio meshes, including transforms and instanced parts. No application changes.
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const root=path.resolve(__dirname,'../web'), out=process.argv[2];
const ctx=vm.createContext({console,document:{createElement:()=>({getContext:()=>({fillText(){}})})}});
ctx.window=ctx;
for(const file of ['three.min.js','model.js','environment.js','scene.js']){
  let code=fs.readFileSync(path.join(root,file),'utf8');
  if(file==='scene.js')code=code.slice(0,code.indexOf('function instances'))+'window.parts={obstacle,debris};})();';
  vm.runInContext(code,ctx,{filename:file});
}
const T=ctx.THREE, scene=new T.Scene(), cam=new T.PerspectiveCamera();
ctx.AquaWorld(scene)({cfg:{wave:1,environment:'lake',visibility:'day'},profile:'balanced',t:0,x:0,y:0,speed:0,yaw:0},cam);
const [sky,water]=scene.children.filter(o=>o.isMesh);
const coast=scene.children.find(o=>o.isGroup);
const vessel=ctx.AquaShapes.vessel(new T.Scene());
vessel.animate(.5,0);vessel.g.scale.set(1.23,1.3,1.46);
const bottle=ctx.parts.debris(true);bottle.rotation.z=1.54;
const objects={vessel:vessel.g,hull:vessel.g,bottle,can:ctx.parts.debris(false),buoy:ctx.parts.obstacle(false),boat:ctx.parts.obstacle(true),coast,water,sky};
let manifest={};
for(const [name,object] of Object.entries(objects)){
 const p=[],n=[],c=[],i=[];
 object.updateMatrixWorld(true);
 object.traverse(o=>{
   if(!o.isMesh||o.material.map)return; // omit two small canvas labels on every backend
   if(name==='hull' && o.isInstancedMesh) return; // moving conveyor cleats are drawn by Godot
   for(let instance=0;instance<(o.isInstancedMesh?o.count:1);instance++){
     const m=new T.Matrix4();
     if(o.isInstancedMesh)o.getMatrixAt(instance,m);
     m.premultiply(o.matrixWorld);
     const geo=o.geometry.clone().applyMatrix4(m), a=geo.attributes, base=p.length/3;
     for(let v=0;v<a.position.count;v++){
       p.push(a.position.getX(v),a.position.getY(v),a.position.getZ(v));
       n.push(a.normal.getX(v),a.normal.getY(v),a.normal.getZ(v));
       const col=o.material.color||new T.Color(0xffffff);
       if(a.color)c.push(a.color.getX(v),a.color.getY(v),a.color.getZ(v),1);
       else c.push(col.r,col.g,col.b,1);
     }
     for(let j=0;j<(geo.index?.count??a.position.count);j++)i.push(base+(geo.index?geo.index.getX(j):j));
   }
 });
 const bin=Buffer.concat([p,n,c,i].map((a,k)=>Buffer.from(new (k===3?Uint32Array:Float32Array)(a).buffer)));
 fs.writeFileSync(path.join(out,name+'.bin'),bin);
 manifest[name]=[p.length/3,i.length];
}
fs.writeFileSync(path.join(out,'meshes.json'), JSON.stringify(manifest));
fs.writeFileSync(path.join(out,'noise.rgba'),water.material.uniforms.noiseMap.value.image.data);
fs.writeFileSync(path.join(out,'water.glsl'),water.material.fragmentShader);
console.log(manifest);
