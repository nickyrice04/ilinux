CC ?= cc
CFLAGS ?= -O2
CFLAGS += -std=c11 -Wall -Wextra -Wpedantic
XML := $(shell pkg-config --variable=pkgdatadir wayland-protocols)/staging/ext-idle-notify/ext-idle-notify-v1.xml
.PHONY: all check clean
all: eyelinux-kbdlight
idle.h: $(XML)
	wayland-scanner client-header $< $@
idle.c: $(XML)
	wayland-scanner private-code $< $@
eyelinux-kbdlight: kbdlight.c policy.h idle.h idle.c
	$(CC) $(CFLAGS) $$(pkg-config --cflags wayland-client) kbdlight.c idle.c $$(pkg-config --libs wayland-client) -o $@
policy-test: test.c policy.h
	$(CC) $(CFLAGS) test.c -o $@
check: eyelinux-kbdlight policy-test
	./policy-test
	./eyelinux-kbdlight --help
	! ./eyelinux-kbdlight --timeout 4
clean:
	rm -f eyelinux-kbdlight policy-test idle.c idle.h
