// Geometry uses metres. The bow points along local +X, starboard is +Z.
window.AquaShapes = (() => {
  const T = THREE, pi = Math.PI;
  const paints = new Map();
  function paint(color) {
    if (color.isMaterial) return color;
    if (!paints.has(color)) paints.set(color, new T.MeshStandardMaterial({color, roughness: .68}));
    return paints.get(color);
  }
  function group(parent, x=0,y=0,z=0) {
    const g = new T.Group();
    g.position.set(x,y,z);
    parent.add(g);
    return g;
  }
  function mesh(g, geo, color,x=0,y=0,z=0) {
    const part = new T.Mesh(geo,paint(color));
    part.position.set(x,y,z);
    g.add(part);
    return part;
  }
  function box(g,color,x,y,z,w,h,d) {
    return mesh(g,new T.BoxGeometry(w,h,d),color,x,y,z);
  }
  function cyl(g,color,x,y,z,r,h,rt=r,n=14) {
    return mesh(g,new T.CylinderGeometry(rt,r,h,n),color,x,y,z);
  }
  function rod(g,color,a,b,r) {
    const start = new T.Vector3(...a), end = new T.Vector3(...b);
    const mid = start.clone().lerp(end,.5), v = end.sub(start);
    const part = cyl(g,color,mid.x,mid.y,mid.z,r,v.length(),r,8);
    part.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),v.normalize());
    return part;
  }
  // Bake solid paints into vertex colors to draw the entire coastline in one batch.
  const solid=new T.MeshStandardMaterial({vertexColors:true,roughness:.68});
  function batch(g) {
    const batches = new Map();
    for (const o of [...g.children]) {
      if (!o.isMesh || o.material.map) continue;
      const geo=o.geometry;
      o.updateMatrix();
      geo.applyMatrix4(o.matrix);
      const {position,normal}=geo.attributes;
      const material=o.material.isMeshStandardMaterial?solid:o.material;
      if (!batches.has(material)) batches.set(material,{p:[],n:[],i:[],colors:[]});
      const {p,n,i,colors}=batches.get(material), base=p.length/3;
      if(material===solid){
        const {r,g,b}=o.material.color;
        for(let k=0;k<position.count;k++)colors.push(r,g,b);
      }
      for (const v of position.array) p.push(v);
      for (const v of normal.array) n.push(v);
      const count=geo.index ? geo.index.count : position.count;
      for(let j=0;j<count;j++) i.push(base+(geo.index ? geo.index.getX(j) : j));
      g.remove(o);
      geo.dispose();
    }
    for (const [material,{p,n,i,colors}] of batches) {
      const geo=new T.BufferGeometry();
      geo.setAttribute('position',new T.Float32BufferAttribute(p,3));
      geo.setAttribute('normal',new T.Float32BufferAttribute(n,3));
      if(colors.length)geo.setAttribute('color',new T.Float32BufferAttribute(colors,3));
      geo.setIndex(i);
      mesh(g,geo,material);
    }
  }
  function lettering(g,text,x,y,z,side) {
    const canvas=document.createElement('canvas');
    canvas.width=512;canvas.height=96;
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='#0b233b';ctx.font='bold 72px sans-serif';
    ctx.fillText(text,8,75,496);
    const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;
    const label=mesh(g,new T.PlaneGeometry(.47,.088),new T.MeshBasicMaterial({map,transparent:true}),x,y,z);
    label.rotation.y=side<0?pi:0;
  }
  function hull(g,color,z,low,high,scale) {
    const shape = new T.Shape();
    shape.moveTo(-.73,-.103);
    shape.lineTo(.42,-.103);
    shape.quadraticCurveTo(.68,-.103,.79,0);
    shape.quadraticCurveTo(.68,.103,.42,.103);
    shape.lineTo(-.73,.103);
    shape.closePath();
    const geo=new T.ExtrudeGeometry(shape,{depth:high-low,bevelSize:.016,bevelThickness:.012,bevelSegments:2});
    geo.rotateX(-pi/2);
    mesh(g,geo,color,0,low,z).scale.set(scale,1,scale);
  }
  function vessel(parent) {
    const g=group(parent);
    const gold=0xffaf19, navy=0x102438, tyre=0x192432, alloy=0x91adbb, ivory=0xe9f4f2;
    const light = color => new T.MeshBasicMaterial({color});
    const glow=light(0x45fff5);
    for (const s of [-1,1]) {
      const z=.39*s;
      hull(g,navy,z,-.142,.066,.97);
      hull(g,gold,z,.074,.211,1);
      hull(g,tyre,z,.053,.078,1.018);
      hull(g,ivory,z,.218,.236,.94);
      lettering(g,'AQUA  /  01',.06,.146,.511*s,s);
      box(g,navy,-.54,.259,z,.25,.035,.166);
      for (let i=0;i<6;i++) box(g,alloy,-.632+i*.036,.28,z,.012,.008,.115);
      for (const x of [-.64,.27,.57]) {
        cyl(g,tyre,x,.26,z,.029,.024);
        cyl(g,alloy,x,.276,z,.021,.008);
      }
      box(g,navy,.664,.257,z,.088,.045,.091);
      box(g,light(s<0?0xff3621:0x21ff9e),.664,.287,z,.065,.016,.072);
      // Bow guide rails and fenders.
      for(const x of [.1,.38,.65]) cyl(g,alloy,x,.31,z+s*.067,.008,.13);
      rod(g,alloy,[.095,.375,z+s*.067],[.66,.375,z+s*.067],.01);
      for(const x of [-.57,.35]) cyl(g,tyre,x,.137,s*.515,.031,.158);
      box(g,tyre,-.742,.061,z,.082,.24,.16);
      cyl(g,navy,-.815,-.043,z,.092,.15).rotation.z=pi/2;
      cyl(g,alloy,-.888,-.043,z,.077,.018).rotation.z=pi/2;
      cyl(g,tyre,-.899,-.043,z,.066,.01).rotation.z=pi/2;
      box(g,glow,-.789,.155,z,.01,.025,.115);
      for(const x of [-.61,-.12]) {
        rod(g,navy,[x,.25,z],[x+.07,.566,s*.326],.021);
        rod(g,alloy,[x,.25,z],[x+.07,.566,s*.326],.010);
      }
    }
    // Perforated collection basket beneath photovoltaics.
    box(g,tyre,-.39,.105,0,.6,.07,.545);
    for(const x of [-.675,-.113]) box(g,navy,x,.23,0,.027,.215,.55);
    for(let i=0;i<14;i++) box(g,alloy,-.693,.23,(i-6.5)*.036,.008,.182,.009);
    for(let i=0;i<3;i++) box(g,alloy,-.694,.153+i*.077,0,.008,.008,.53);
    box(g,gold,-.686,.341,0,.035,.028,.56);
    box(g,ivory,-.312,.57,0,.682,.048,.798);
    for(const s of [-1,1]) {
      box(g,navy,-.317,.598,s*.191,.626,.01,.369);
      for(let i=0;i<6;i++) for(let j=0;j<4;j++) {
        box(g,(i+j)%2?0x22466a:0x1b395c,-.317+(i-2.5)*.102,.605,s*(.054+j*.091),.098,.006,.087);
      }
      for(let i=0;i<3;i++) box(g,alloy,-.317,.609,s*(.099+i*.091),.617,.002,.002);
    }
    // Sensor crossbar, RGB camera, GNSS antenna, spinning scanner.
    box(g,navy,-.042,.639,0,.09,.071,.86);
    box(g,ivory,.019,.643,0,.071,.086,.147);
    cyl(g,tyre,.061,.646,0,.034,.035).rotation.z=pi/2;
    cyl(g,0x225f8d,.08,.646,0,.023,.007).rotation.z=pi/2;
    cyl(g,alloy,-.04,.729,0,.029,.12);
    cyl(g,navy,-.04,.786,0,.079,.034);
    cyl(g,0x164663,-.04,.829,0,.07,.052);
    cyl(g,ivory,-.04,.863,0,.077,.022);
    const scan=group(g,-.04,.829,0);
    box(scan,glow,.071,0,0,.006,.025,.018);
    cyl(g,alloy,-.046,.732,-.319,.01,.16);
    cyl(g,ivory,-.046,.818,-.319,.049,.029,.042);
    cyl(g,navy,-.042,.811,.312,.007,.33,.003);
    cyl(g,tyre,-.042,.689,.312,.016,.053);
    cyl(g,navy,-.536,.641,0,.038,.068);
    const beacon=mesh(g,new T.CylinderGeometry(.028,.032,.056,16),light(0xff9412),-.536,.703,0);
    const conveyor=group(g,.334,.154,0);
    conveyor.rotation.z=-.405;
    box(conveyor,tyre,0,0,0,.936,.049,.462);
    for(const s of [-1,1]) {
      box(conveyor,alloy,0,0,s*.237,.992,.081,.019);
      box(conveyor,gold,0,.05,s*.237,.992,.022,.026);
      cyl(conveyor,navy,s*.464,0,0,.042,.46).rotation.x=pi/2;
    }
    batch(conveyor);
    const cleats=new T.InstancedMesh(new T.BoxGeometry(.014,.027,.45),paint(0x536877),16);
    const move=new T.Matrix4();
    cleats.frustumCulled=false;
    conveyor.add(cleats);
    batch(g);
    return {g, animate(time,beltPhase) {
      scan.rotation.y=time*7;
      beacon.material.color.setHex(time%1<.19?0xffee5a:0xe9790a);
      for(let i=0;i<16;i++){
        cleats.setMatrixAt(i,move.makeTranslation(.464-((i/16+beltPhase)%1)*.928,.037,0));
      }
      cleats.instanceMatrix.needsUpdate=true;
    }};
  }
  return {vessel,group,mesh,box,cyl,rod,batch};
})();
