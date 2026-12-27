#version 450
// A full-screen grid of cells x cells quads (two triangles each) per instance (layer). Layer L sits at depth
// 0.9 - L * 0.001 and adds 1/255 to red. Millions of small triangles overflow the tiler's parameter memory, which
// forces partial renders (store, then reload colour and depth). The last instance ("occluded") is behind
// everything and writes green: it must never appear if depth survived every partial render.
layout(push_constant) uniform P { uint cells; uint layers; uint occluded; uint pad; } p;
layout(location = 0) flat out vec4 col;
void main() {
  uint quad = uint(gl_VertexIndex) / 6u, k = uint(gl_VertexIndex) % 6u;
  uint cx = quad % p.cells, cy = quad / p.cells;
  const uvec2 corner[6] = uvec2[](uvec2(0,0), uvec2(1,0), uvec2(0,1), uvec2(1,0), uvec2(1,1), uvec2(0,1));
  vec2 pos = (vec2(uvec2(cx, cy) + corner[k]) / float(p.cells)) * 2.0 - 1.0;
  uint L = uint(gl_InstanceIndex);
  bool occ = p.occluded != 0u && L == p.layers;
  float z = occ ? 0.95 : 0.9 - float(L) * 0.001;
  gl_Position = vec4(pos, z, 1.0);
  col = occ ? vec4(0.0, 1.0, 0.0, 0.0) : vec4(1.0 / 255.0, 0.0, 0.0, 0.0);
}
