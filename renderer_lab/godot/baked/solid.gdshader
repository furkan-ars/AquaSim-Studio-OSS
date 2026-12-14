shader_type spatial;
render_mode unshaded,cull_disabled,fog_disabled;
uniform vec3 eye;
uniform vec3 boat;
uniform float clockS;
uniform float power;
varying vec3 world;
varying vec3 tint;
varying vec3 slopeNormal;

uniform vec3 sky=vec3(0.0561,0.2747,0.5972);
uniform vec3 horizon=vec3(0.6867,0.8879,0.9560);
uniform vec3 water=vec3(0.0021,0.0844,0.1441);
uniform vec3 shallows=vec3(0.0395,0.5271,0.4233);
const vec2 waterSize=vec2(30.0,20.0);
uniform float amplitude=0.047;
uniform float fogDensity=0.011;
uniform float night=0.0;
uniform float pool=0.0;
void vertex(){ vec3 p=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;
        world=p; tint=COLOR.rgb; slopeNormal=MODEL_NORMAL_MATRIX*NORMAL;
        POSITION=PROJECTION_MATRIX*VIEW_MATRIX*vec4(p,1.0);
    }
    void fragment(){
    
vec3 n=normalize(slopeNormal);
float lightAmount=0.52+0.65*max(0.0,dot(n,normalize(vec3(-45.0,38.0,-32.0))))+0.16*n.y;
vec3 color=tint*lightAmount*(1.0-0.65*night);
vec3 diff=eye-world;
color=mix(color,horizon,1.0-exp(-fogDensity*fogDensity*dot(diff,diff)));
ALBEDO=OUTPUT_IS_SRGB?pow(clamp(color,vec3(0.0),vec3(1.0)),vec3(1.0/2.2)):color; }