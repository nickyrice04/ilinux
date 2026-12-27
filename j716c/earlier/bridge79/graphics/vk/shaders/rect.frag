#version 450
layout(location = 0) flat in uint rgba;
layout(location = 0) out vec4 o;
void main() { o = unpackUnorm4x8(rgba); }
