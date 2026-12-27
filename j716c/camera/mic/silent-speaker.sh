#!/bin/bash
# Inside box.sh: does optional/voice-mic.conf work while nothing plays, does it stop when unused, and is it never the default?
cd "$(dirname "$(readlink -f "$0")")"; T=/run/user/1000/t; mkdir -p $T/pw $T/state $T/cfg; [ -e /run/user/1000/pipewire-0 ] && exit 1
export PIPEWIRE_CONFIG_DIR=$T/pw XDG_CONFIG_HOME=$T/cfg XDG_STATE_HOME=$T/state LV2_PATH=/usr/lib/lv2
awk '/description = "echo path"/{s=1} !s{print} s&&/target.object = "test.array" stream.dont-remix = true node.dont-fallback = true \} \} \}/{s=0}' conf/pipewire.conf | sed '/#EC#/d; s#test\.spk#sgv2.voicing.j716#g; s#test\.mic"#sgv2.mic.j716"#g' > $T/pw/pipewire.conf; cp /usr/share/pipewire/client.conf $T/pw/
pipewire 2>$T/log & A=$!; sleep 1; wireplumber -p policy 2>/dev/null & B=$!; sleep 1; pipewire -c $PWD/optional/voice-mic.conf 2>$T/log2 & D=$!; sleep 8; cat $T/log $T/log2 | grep -v dbus | head -5
st() { pw-dump | python3 -c "import json,sys;print('$1',{p['node.name']:i['info']['state'] for i in json.load(sys.stdin) for p in [(i.get('info') or {}).get('props') or {}] if p.get('node.name','').startswith(('sgv2','voice'))})"; }
st idle; wpctl inspect @DEFAULT_AUDIO_SOURCE@ | grep node.name
pw-record --raw --target voice-mic --rate 48000 --channels 1 --format f32 $T/v.f32 & R=$!; sleep 1; pw-play --raw --target test.array --rate 48000 --channels 3 --channel-map AUX0,AUX1,AUX2 --format f32 <(tail -c +$((16*48000*12+1)) room/near.f32 | head -c $((4*48000*12))) & P=$!; sleep 3; st recording; sleep 2; kill $R; wait $R $P
python3 -c "import array,math;a=array.array('f',open('$T/v.f32','rb').read());print('seconds',len(a)/48000,'rms dB',round(20*math.log10(max(1e-9,math.sqrt(sum(x*x for x in a)/max(1,len(a))))),1))"; sleep 7; st after; kill $D $B $A; wait
