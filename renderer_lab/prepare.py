"""Generate common geometry and shaders from the read-only Studio assets."""
import base64, json, re, subprocess, sys
from pathlib import Path
from PySide6.QtGui import QImage
HERE=Path(__file__).resolve().parent
DATA=HERE.parent/'build/renderer-lab/data'
DATA.mkdir(parents=True,exist_ok=True)
subprocess.run(['node',HERE/'export.cjs',DATA],check=True)
noise=(DATA/'noise.rgba').read_bytes()
assert QImage(noise,256,256,QImage.Format.Format_RGBA8888).save(str(DATA/'noise.png'))
src=(DATA/'water.glsl').read_text()
water=src.split('void main(){')[1].split('gl_FragColor')[0]
noise_fn=('float noise'+src.split('float noise')[1].split('void main')[0])
common="""
const vec3 sky=vec3(0.0561,0.2747,0.5972);
const vec3 horizon=vec3(0.6867,0.8879,0.9560);
const vec3 water=vec3(0.0021,0.0844,0.1441);
const vec3 shallows=vec3(0.0395,0.5271,0.4233);
const vec2 waterSize=vec2(30.0,20.0);
const float amplitude=0.047;
const float fogDensity=0.011;
const float night=0.0;
const float pool=0.0;
"""
surface="""
vec3 d=normalize(world-eye);
float h=max(0.0,dot(d,normalize(vec3(-45.0,38.0,-32.0))));
vec3 color=mix(horizon,sky,smoothstep(-0.05,0.72,d.y));
color+=vec3(1.0,0.87,0.61)*(pow(h,32.0)*0.45+smoothstep(0.9991,0.9996,h));
"""
solid="""
vec3 n=normalize(slopeNormal);
float lightAmount=0.52+0.65*max(0.0,dot(n,normalize(vec3(-45.0,38.0,-32.0))))+0.16*n.y;
vec3 color=tint*lightAmount;
vec3 diff=eye-world;
color=mix(color,horizon,1.0-exp(-fogDensity*fogDensity*dot(diff,diff)));
"""
wave="""p.y=0.047*(0.55*sin(p.x*2.5+p.z+clockS*2.0)+0.32*sin(3.0*p.z-clockS*1.7)+0.13*sin(p.x*4.0-p.z*3.0+clockS));"""
def clean(s):
    s=re.sub(r'(?<![a-zA-Z0-9_])\.(?=\d)','0.',s)
    s=re.sub(r'(\d)\.(?![\dA-Za-z_])',r'\1.0',s)
    return re.sub(r'\bnoise\b','aquaNoise',s).replace('cameraPosition','eye').replace('texture2D','texture').replace('time','clockS')
vary='varying vec3 world;\nvarying vec3 tint;\nvarying vec3 slopeNormal;\n'
uniforms='uniform vec3 eye;\nuniform vec3 boat;\nuniform float clockS;\nuniform float power;\n'
web={}
for kind,body in [('water',water),('sky',surface),('solid',solid)]:
    motion=wave if kind=='water' else ''
    functions=common+(clean(noise_fn) if kind=='water' else '')
    body=clean(body)
    srgb='pow(clamp(color,vec3(0.0),vec3(1.0)),vec3(1.0/2.2))'
    gd='shader_type spatial;\nrender_mode unshaded,cull_disabled,fog_disabled;\n'+uniforms+vary
    if kind=='water':gd+='uniform sampler2D noiseMap : repeat_enable,filter_linear_mipmap;\n'
    gd+=functions+'void vertex(){ vec3 p=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;'+motion+"""
        world=p; tint=COLOR.rgb; slopeNormal=MODEL_NORMAL_MATRIX*NORMAL;
        POSITION=PROJECTION_MATRIX*VIEW_MATRIX*vec4(p,1.0);
    }
    void fragment(){
    """+body+'ALBEDO=OUTPUT_IS_SRGB?'+srgb+':color; }'
    gd=gd.replace('p.y=0.047*','p.y=amplitude*')
    gd=gd.replace('const float ','uniform float ').replace('const vec3 ','uniform vec3 ')
    if kind=='solid':
        gd=gd.replace('tint*lightAmount','tint*lightAmount*(1.0-0.65*night)')
    (DATA/(kind+'.gdshader')).write_text(gd)
    qvary=vary.replace('varying','VARYING')
    (DATA/(kind+'.vert')).write_text(qvary+'void MAIN(){ vec3 p=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;'+motion+"""
        world=p; tint=COLOR.rgb; slopeNormal=NORMAL_MATRIX*NORMAL;
        POSITION=VIEWPROJECTION_MATRIX*vec4(p,1.0); }
    """)
    # Qt's PNG upload and the other two engines' raw byte uploads have opposite V origins.
    qt_functions=functions.replace('(uv+0.5)/256.0','(vec2(uv.x,255.0-uv.y)+0.5)/256.0')
    (DATA/(kind+'.frag')).write_text(qvary+qt_functions+'void MAIN(){'+body+'FRAGCOLOR=vec4('+srgb+',1.0); }')
    web[kind]=[vary+uniforms+'attribute vec4 pigment; void main(){vec3 p=(modelMatrix*vec4(position,1.0)).xyz;'+motion+"""
        world=p; tint=pigment.rgb; slopeNormal=mat3(modelMatrix)*normal;
        gl_Position=projectionMatrix*viewMatrix*vec4(p,1.0); }""",
        vary+uniforms+'uniform sampler2D noiseMap;\n'+functions+'void main(){'+body+'gl_FragColor=vec4('+srgb+',1.0); }']
meshes=json.loads((DATA/'meshes.json').read_text())
def b64(path):return base64.b64encode(path.read_bytes()).decode()
payload=dict(shaders=web,meshes={k:[*v,b64(DATA/(k+'.bin'))] for k,v in meshes.items()},noise=b64(DATA/'noise.rgba'))
(DATA/'scene-data.js').write_text('const bundle='+json.dumps(payload)+';')
