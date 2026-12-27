#version 450
// Axis-aligned rectangles in pixel units from a storage buffer: x0 y0 x1 y1 depth colour(packed RGBA8).
// Edges sit on whole pixels, so coverage is exact and the CPU reference is exact.
layout(std430, binding = 0) readonly buffer Rects { uvec4 r[]; } rects;   // pairs: (x0,y0,x1,y1), (depth bits, rgba, 0, 0)
layout(push_constant) uniform P { vec2 size; uint first; uint pad; } p;
layout(location = 0) flat out uint rgba;
void main() {
  uint q = p.first + gl_InstanceIndex;
  uvec4 a = rects.r[2u * q], b = rects.r[2u * q + 1u];
  const uvec2 corner[6] = uvec2[](uvec2(0,0), uvec2(1,0), uvec2(0,1), uvec2(1,0), uvec2(1,1), uvec2(0,1));
  uvec2 c = corner[gl_VertexIndex];
  vec2 px = vec2(c.x == 0u ? a.x : a.z, c.y == 0u ? a.y : a.w);
  gl_Position = vec4(px / p.size * 2.0 - 1.0, uintBitsToFloat(b.x), 1.0);
  rgba = b.y;
}
