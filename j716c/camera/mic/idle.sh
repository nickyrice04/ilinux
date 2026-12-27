#!/bin/bash
# Inside box.sh: with nothing recording, does the microphone chain stop? $1 = none | ec | ec-passive
cd "$(dirname "$(readlink -f "$0")")"; T=/run/user/1000/t; mkdir -p $T/pw $T/state $T/cfg; [ -e /run/user/1000/pipewire-0 ] && exit 1
export PIPEWIRE_CONFIG_DIR=$T/pw XDG_CONFIG_HOME=$T/cfg XDG_STATE_HOME=$T/state LV2_PATH=/usr/lib/lv2
awk '/description = "echo path"/{s=1} !s{print} s&&/target.object = "test.array" stream.dont-remix = true node.dont-fallback = true \} \} \}/{s=0}' conf/pipewire.conf > $T/pw/pipewire.conf
case $1 in none) sed -i '/#EC#/d' $T/pw/pipewire.conf;; ec) sed -i 's/#EC#//; s/@ECARGS@//' $T/pw/pipewire.conf;; ec-passive) sed -i 's/#EC#//; s/@ECARGS@//; s/node.name = "ec.in"/& node.passive = true/; s/node.name = "ec.ref"/& node.passive = true/' $T/pw/pipewire.conf;; esac
cp /usr/share/pipewire/client.conf $T/pw/
pipewire 2>$T/log & A=$!; sleep 1; wireplumber -p policy 2>/dev/null & B=$!; sleep 9; cat $T/log | head -3
pw-dump | python3 -c "import json,sys;print('$1',{p['node.name']:i['info']['state'] for i in json.load(sys.stdin) for p in [(i.get('info') or {}).get('props') or {}] if p.get('node.name','').startswith(('test','ec'))})"
kill $B $A; wait
