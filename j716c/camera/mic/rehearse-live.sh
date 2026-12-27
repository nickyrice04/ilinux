#!/bin/bash
# Rehearse ../live-mic.sh's real recording path inside the private sound system, where nodes carry the live names. Run as: box.sh rehearse-live.sh
cd "$(dirname "$(readlink -f "$0")")"; T=/run/user/1000/t; mkdir -p $T/pw $T/state $T/cfg; ln -s $PWD/room $T/room
export PIPEWIRE_CONFIG_DIR=$T/pw XDG_CONFIG_HOME=$T/cfg XDG_STATE_HOME=$T/state LV2_PATH=/usr/lib/lv2
[ -e /dev/snd ] || [ -e /run/user/1000/pipewire-0 ] && { echo "not in the box"; exit 1; }
sed -e "s#@ROOM@#$PWD/room#; s#test\.spk#sgv2.voicing.j716#g; s#test\.mic\"#sgv2.mic.j716\"#g; /#EC#/d" -e '/module-access/a { name = libpipewire-module-filter-chain args = { filter.graph = { nodes = [ { type = builtin label = copy name = a } ] } capture.props = { node.name = "raw.in" audio.position = [ AUX0 AUX1 AUX2 ] stream.capture.sink = true target.object = "test.array" stream.dont-remix = true node.passive = true } playback.props = { node.name = "sgv2.mic.raw.j716" media.class = "Audio/Source/Internal" audio.position = [ AUX0 AUX1 AUX2 ] node.passive = true } } }' conf/pipewire.conf > $T/pw/pipewire.conf
sed -i "s#@ROOM@#$PWD/room#g" $T/pw/pipewire.conf; cp /usr/share/pipewire/client.conf $T/pw/
pipewire 2>$T/pw.log & A=$!; sleep 1; wireplumber -p policy 2>/dev/null & B=$!; sleep 2; wpctl set-default $(pw-dump | python3 -c "import json,sys;print(next(i['id'] for i in json.load(sys.stdin) if ((i.get('info') or {}).get('props') or {}).get('node.name')=='sgv2.mic.j716'))"); cat $T/pw.log
( pw-play --raw --target test.array --rate 48000 --channels 3 --channel-map AUX0,AUX1,AUX2 --format f32 <(head -c $((24*48000*12)) room/near.f32) ) & C=$!; sleep 2
work/venv/bin/python -IB ../tools/mic.py --go "$@"; echo "exit $?"
kill $C $B $A 2>/dev/null; wait
