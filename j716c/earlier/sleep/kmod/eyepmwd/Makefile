# Out-of-tree build. KDIR is a configured kernel build tree (O= directory or
# /lib/modules/<release>/build); MO keeps objects out of the source directory.
obj-m := eyepmwd.o
KDIR ?= /lib/modules/$(shell uname -r)/build
MO ?= $(CURDIR)/build

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) MO=$(MO) modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) MO=$(MO) clean
