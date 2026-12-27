mp.add_hook("on_unload", 50, function()
    print("check",mp.get_property("decoder-frame-drop-count"),mp.get_property("frame-drop-count"),mp.get_property("estimated-frame-count"),mp.get_property("estimated-frame-number"),mp.get_property("video-frame-info/picture-type"))
end)
