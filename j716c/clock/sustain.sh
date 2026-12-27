#!/bin/bash
# sustain.sh LABEL: 18 busy threads for 45 s, then the controller's own record of fans and limits.
cd "$(dirname "$0")"; python3 -IB -c "import sys;sys.path.insert(0,'.');import hold;hold.run('sustain-$1',18,45)"
python3 -c "import json;x=json.load(open('/run/ilinux-cpu/thermal.json'));print('$1 fans',x['fans_rpm'],'assist',x['fan_assist']['status'],x['fan_assist']['engagements'],'ceiling',x['cap_khz']//1000,'events',x['events'])"; sleep 20
