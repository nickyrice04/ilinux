CC ?= cc
CFLAGS ?= -O2
CFLAGS += -std=gnu11 -Wall -Wextra
XML := $(shell pkg-config --variable=pkgdatadir wayland-protocols)/staging/ext-idle-notify/ext-idle-notify-v1.xml
PWR := proto/wlr-output-power-management-unstable-v1.xml
LIBS := $(shell pkg-config --cflags --libs wayland-client libsystemd) -lm
.PHONY: all check clean
all: eyelinux-light
%.h: ; wayland-scanner client-header $< $@
%.c: ; wayland-scanner private-code $< $@
idle.h idle.c: $(XML)
power.h power.c: $(PWR)
policy.h light.c: ;
eyelinux-light: light.c policy.h idle.h idle.c power.h power.c
	$(CC) $(CFLAGS) light.c idle.c power.c $(LIBS) -o $@
tests/sim: tests/sim.c policy.h ../../../dim/policy.h ../idle/kbdlight/policy.h
	$(CC) $(CFLAGS) tests/sim.c -lm -o $@
tests/%-server.h: ; wayland-scanner server-header $< $@
tests/idle-server.h: $(XML)
tests/power-server.h: $(PWR)
tests/room: tests/room.c tests/idle-server.h tests/power-server.h idle.c power.c
	$(CC) $(CFLAGS) -Itests tests/room.c idle.c power.c $(shell pkg-config --cflags --libs wayland-server) -o $@
tests/sick.so: tests/sick.c
	$(CC) $(CFLAGS) -shared -fPIC $< -ldl -o $@
check: eyelinux-light tests/sim tests/room tests/sick.so tests/*-server.h
	./tests/sim | grep -E '^(ok|FAIL|[0-9])'
	python3 -B tests/whole.py
	./tests/scripts.sh
clean:
	rm -f eyelinux-light idle.[ch] power.[ch] tests/sim tests/room tests/sick.so tests/*-server.h
