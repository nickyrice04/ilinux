# QEMU bench only (bench/build_wdnetsim.sh). KDIR: the QEMU test kernel's build tree.
# WDNET_SRC: the patched drivers/soc/apple (sleep-s2idle-wdt.h); WDNET_GEN: the directory
# where tests/wdnet/extract.py wrote wdnet_extract.h from that tree's sleep.c.
obj-m := wdnetsim.o
# The net's park and unpark need s2idle ops, which a module cannot install: unused here.
ccflags-y += -I$(WDNET_GEN) -I$(WDNET_SRC) -Wno-unused-function
KDIR ?= /lib/modules/$(shell uname -r)/build
MO ?= $(CURDIR)/build

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) MO=$(MO) WDNET_SRC=$(WDNET_SRC) WDNET_GEN=$(WDNET_GEN) modules
