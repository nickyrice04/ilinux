#!/bin/bash
# Inside walls/lab/nest: a real Chromium window with the owner's usual flags; the page puts its graphics chip into the window title.
cat > /tmp/p.html <<'H'
<title>wait</title><script>const g=document.createElement("canvas").getContext("webgl2");const e=g&&g.getExtension("WEBGL_debug_renderer_info");let n=0,t=performance.now();(function f(){n++;const d=performance.now()-t;d<2000?requestAnimationFrame(f):document.title="RESULT "+navigator.userAgent.match(/Chrome.\d+/)[0]+" | "+(e?g.getParameter(e.UNMASKED_RENDERER_WEBGL):"no webgl")+" | "+Math.round(n*1000/d)+" frames a second"})()</script>
H
chromium --ozone-platform=wayland --enable-features=TouchpadOverscrollHistoryNavigation,OverlayScrollbar --user-data-dir=/tmp/prof --no-first-run --password-store=basic /tmp/p.html >/dev/null 2>&1 &
for i in $(seq 60); do sleep .4; r=$(hyprctl clients -j | jq -r '.[].title' | grep RESULT) && break; done; echo "${r:-no result}"; hyprctl clients -j | jq -r '.[]|"\(.class) \(.size)"'
