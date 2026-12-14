shader_type spatial;
render_mode unshaded,cull_disabled,fog_disabled;
uniform vec3 eye;
uniform vec3 boat;
uniform float clockS;
uniform float power;
varying vec3 world;
varying vec3 tint;
varying vec3 slopeNormal;
uniform sampler2D noiseMap : repeat_enable,filter_linear_mipmap;

uniform vec3 sky=vec3(0.0561,0.2747,0.5972);
uniform vec3 horizon=vec3(0.6867,0.8879,0.9560);
uniform vec3 water=vec3(0.0021,0.0844,0.1441);
uniform vec3 shallows=vec3(0.0395,0.5271,0.4233);
const vec2 waterSize=vec2(30.0,20.0);
uniform float amplitude=0.047;
uniform float fogDensity=0.011;
uniform float night=0.0;
uniform float pool=0.0;
float aquaNoise(vec2 p){
        vec2 f=fract(p);
        vec2 uv=floor(p)+f*f*(3.0-2.0*f);
        return texture(noiseMap,(uv+0.5)/256.0).r;
      }
      void vertex(){ vec3 p=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;p.y=amplitude*(0.55*sin(p.x*2.5+p.z+clockS*2.0)+0.32*sin(3.0*p.z-clockS*1.7)+0.13*sin(p.x*4.0-p.z*3.0+clockS));
        world=p; tint=COLOR.rgb; slopeNormal=MODEL_NORMAL_MATRIX*NORMAL;
        POSITION=PROJECTION_MATRIX*VIEW_MATRIX*vec4(p,1.0);
    }
    void fragment(){
    
        vec2 p=world.xz;
        vec3 viewDir=normalize(eye-world);
        float dist=distance(eye,world);
        vec2 t=vec2(-0.31,0.13)*clockS;
        float a=aquaNoise(p*vec2(1.1,3.3)+t);
        float b=aquaNoise(p*vec2(3.4,1.4)-t);
        float ripple=aquaNoise(p*vec2(5.0,13.0)+2.0*t+a*1.5);
        vec2 slope=vec2(a-0.5,b-0.5)*(0.18+amplitude*1.75)+(ripple-0.5)*0.13;
        vec3 norm=normalize(vec3(slope.x,1.0,slope.y));
        vec3 ray=reflect(-viewDir,norm);
        float fresnel=pow(1.0-clamp(dot(viewDir,norm),0.0,1.0),3.0);
        float depth=min(waterSize.x-abs(p.x),waterSize.y-abs(p.y));
        float edge=1.0-smoothstep(0.0,5.0,depth+a-0.5);
        vec3 color=mix(water,shallows,0.11+0.74*edge+0.16*a+0.06*ripple);
        color*=0.84+0.24*b+0.08*ripple;
        vec2 tiles=abs(fract((p+ray.xz*0.15)*2.0)-0.5);
        color+=pool*0.055*smoothstep(0.456,0.498,max(tiles.x,tiles.y));
        vec3 reflection=mix(horizon,sky,smoothstep(0.0,0.66,ray.y));
        reflection=mix(reflection,vec3(0.045,0.13,0.14)*(1.0-night*0.89),1.0-smoothstep(0.01,0.18,ray.y));
        color=mix(color,reflection,0.08+0.82*fresnel);
        float glint=max(0.0,dot(ray,normalize(vec3(-45.0,38.0,-32.0))));
        color+=vec3(1.0,0.94,0.79)*(0.18*pow(glint,27.0)+1.65*pow(glint,280.0))*(1.0-night*0.87);
        vec2 d=p-boat.xy;
        vec2 local=vec2(dot(d,vec2(cos(boat.z),-sin(boat.z))),dot(d,vec2(sin(boat.z),cos(boat.z))));
        color*=0.5+0.5*smoothstep(0.6,1.45,length(local*vec2(0.84,1.13)));
        float aft=-local.x;
        float foam=1.0-smoothstep(0.018,0.12+0.038*max(0.0,aft),abs(abs(local.y)-(0.64+0.24*aft+0.105*(a-0.5))));
        foam*=smoothstep(-0.86,-0.35,aft)*(1.0-smoothstep(0.5,4.8,aft));
        float jet=(1.0-smoothstep(0.02,0.32,abs(abs(local.y)-0.54)))*smoothstep(0.88,1.25,aft)*(1.0-smoothstep(1.25,3.75,aft));
        color=mix(color,horizon,clamp((foam+jet)*power*(0.18+0.77*ripple),0.0,0.94));
        color=mix(color,horizon,1.0-exp(-fogDensity*fogDensity*dist*dist));
        ALBEDO=OUTPUT_IS_SRGB?pow(clamp(color,vec3(0.0),vec3(1.0)),vec3(1.0/2.2)):color; }