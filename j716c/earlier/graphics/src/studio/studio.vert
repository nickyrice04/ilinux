#version 460
// 3-D instanced materials, with a perspective camera, fixed throughout the timing pass.
layout(location=0) in vec3 vertex;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 coords;
layout(location=0) out vec3 P;
layout(location=1) out vec3 N;
layout(location=2) out vec2 st;
layout(location=3) flat out uint sampleID;
mat3 aroundX(float a){
    float s=sin(a),c=cos(a);return mat3(1,0,0, 0,c,s, 0,-s,c);
}
mat3 aroundY(float a){
    float s=sin(a),c=cos(a);return mat3(c,0,s, 0,1,0, -s,0,c);
}
void main(){
    uint i=gl_InstanceIndex;
    vec2 g=vec2(i%5u,i/5u)-vec2(2,1);
    mat3 rot=aroundY(.1+.3*g.x-.13*g.y)*aroundX(.22+.4*g.y+.06*g.x);
    vec3 pos=rot*vertex+vec3(g*2.22,15+.4*g.x+.22*g.y);
    gl_Position=vec4(pos.x*2.18,-pos.y*3.875,1.04081633*pos.z-2.04081633,pos.z);
    P=pos;
    N=rot*normal;
    st=coords;
    sampleID=i;
}
