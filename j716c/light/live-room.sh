#!/bin/bash
# For the coordinator, once the calibration is installed and before apply.sh: 30 s with the real light sensor, to set the ends of the curve.
# Only reads. No level is changed, nothing is installed, no root. Expected: a steady value, a clear drop while the sensor is covered, the first value again.
#   writes saved/room.json (everything measured) and saved/ends.conf (what apply.sh installs). Exit 1: no reading or no clear drop, then no ends.conf.
#   stops at five failed readings in a row or at the first new kernel message about the sensor. Never retries.
cd "$(dirname "$(realpath "$0")")"; exec timeout -k 5 70 python3 -IB room.py
