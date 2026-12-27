-- Apply only to a single ordinary, low-rate H.264 stream before mpv starts its decoder.
-- mpv resets the override between files. Keep the user's playback and hardware options.
mp.add_hook("on_preloaded", 50, function()
    if mp.get_property_number("vd-lavc-threads") ~= 0
        or mp.get_property("hwdec") ~= "no"
        or mp.get_property_number("speed") ~= 1
        or mp.get_property_bool("option-info/vd-lavc-threads/set-from-commandline")
        or mp.get_property_bool("option-info/vd-lavc-threads/set-locally")
        or mp.get_property_bool("demuxer-via-network") then return end
    local video
    for _, t in ipairs(mp.get_property_native("track-list", {})) do
        if t.type == "video" and not t.albumart then
            if video then return end
            video = t
        end
    end
    if not video or video.codec ~= "h264" or video.external then return end
    local w, h, fps = video["demux-w"], video["demux-h"], video["demux-fps"]
    if not (w and h and fps and w > 0 and h > 0 and fps > 0 and
            w <= 1920 and h <= 1080 and fps <= 30.01) then return end
    mp.set_property_number("file-local-options/vd-lavc-threads", 2)
end)
