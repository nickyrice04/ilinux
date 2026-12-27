#version 460
// Components of the specialization key change the pipeline, not just the input.
layout(constant_id=0) const uint MATERIAL=0u;
layout(set=0,binding=0) uniform sampler2D map;
layout(location=0) in vec3 P;
layout(location=1) in vec3 N;
layout(location=2) in vec2 st;
layout(location=3) flat in uint sampleID;
layout(location=0) out vec4 out_color;
const float PI=3.14159265;
float sq(float u){return u*u;}
vec3 shade(vec3 n,vec3 v,vec3 l,float roughness,vec3 albedo,float metal){
    vec3 h=normalize(v+l);
    float nl=max(0.,dot(n,l)),nv=max(.001,dot(n,v));
    float D=sq(roughness)/(PI*sq(1.+(sq(roughness)-1.)*sq(max(dot(n,h),0.))));
    float k=.125*sq(roughness+1.);
    float G=1./(4.*mix(nl,1.,k)*mix(nv,1.,k));
    vec3 F0=mix(vec3(.04),albedo,metal);
    vec3 F=F0+(1.-F0)*pow(clamp(1.-dot(v,h),0.,1.),5.);
    return nl*(G*D*F+(1.-F)*albedo*(1.-metal)*.31830989);
}
void main(){
    float index=float(MATERIAL+5u)/103.;
    vec2 uv=st*vec2(2.+float(MATERIAL%3u),1.+float(MATERIAL%2u));
    vec3 tile=texture(map,uv).rgb;
    if((MATERIAL&1u)!=0u)tile=mix(tile,texture(map,uv.yx*2.05).gbr,.36);
    vec3 base=mix(vec3(.016,.19,.22),vec3(.985,.38,.084),float(sampleID%5u)*.25);
    if((MATERIAL&2u)!=0u)base=mix(base,vec3(.3,.52,.95),.29+.16*tile.z);
    vec3 albedo=base*(.44+.76*tile.x+.22*index);
    vec3 n=normalize(N);
    if((MATERIAL&4u)!=0u)n=normalize(n+(tile-vec3(.5))*.18);
    float roughness=.18+.59*tile.y;
    float metal=((MATERIAL&8u)!=0u)?.58:.13;
    vec3 v=normalize(-P);
    vec3 c=shade(n,v,normalize(vec3(1.2,2.,-1.8)),roughness,albedo,metal)*vec3(3.9,3.7,3.1);
    if((MATERIAL&16u)!=0u)c+=shade(n,v,normalize(vec3(-1.,.3,-.28)),roughness,albedo,metal)*vec3(.6,2.1,2.45);
    if((MATERIAL&32u)!=0u)c+=shade(n,v,normalize(vec3(1.,-1.,.25)),roughness,albedo,metal)*vec3(1.5,.75,.1);
    if((MATERIAL&64u)!=0u)c+=.2*albedo*texture(map,uv*5.1).rgb;
    c+=albedo*(.22+.06*n.y)+vec3(.08,.17,.22)*pow(1.-max(0.,dot(n,v)),3.);
    out_color=vec4(sqrt(max(c,vec3(0))/(1.+c)),1.);
}
