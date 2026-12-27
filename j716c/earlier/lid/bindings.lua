
-- Eyelinux immediate internal panel power on the MacBook lid switch.
o.rebind("switch:on:Apple SMC power/lid events", "Lid close, panel off", "eyelinux-lid close", { locked = true })
o.rebind("switch:off:Apple SMC power/lid events", "Lid open, panel on", "eyelinux-lid open", { locked = true })
