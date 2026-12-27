#version 450
// One triangle with a diagonal edge for the MSAA scene (positions in pixels, push constant).
layout(push_constant) uniform P { vec2 size; vec2 a; vec2 b; vec2 c; } p;
void main() {
  vec2 v = gl_VertexIndex == 0 ? p.a : gl_VertexIndex == 1 ? p.b : p.c;
  gl_Position = vec4(v / p.size * 2.0 - 1.0, 0.5, 1.0);
}
