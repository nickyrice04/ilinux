-- Keep only your personal keybinding overrides here. Add new bindings with
-- o.bind or replace defaults with o.rebind.

-- See current bindings and descriptions:
--   omarchy menu keybindings --print

-- To disable every Omarchy default binding, set this in
-- ~/.config/hypr/hyprland.lua before require("default.hypr.omarchy"), then add
-- only the bindings you want below:
--   omarchy_default_bindings = false

-- To disable all preinstalled app/webapp bindings, set:
--   omarchy_preinstalled_bindings = false

-- Add a new binding.
-- o.bind("SUPER + SHIFT + R", "SSH", "alacritty -e ssh your-server")

-- Change an existing binding. o.rebind takes the same arguments as o.bind.
-- This example replaces the default file manager with Flea.
-- o.rebind("SUPER + SHIFT + F", "File manager", { launch = "flea" })

-- Disable a default binding without replacing it.
-- hl.unbind("SUPER + SHIFT + B")

-- Logitech MX Keys examples:
-- o.bind("SUPER + H", nil, "voxtype record toggle")
-- o.bind("SUPER + PERIOD", nil, { panel = "omarchy.emojis" })

-- iLinux, MacBook Pro 16-inch (J716c): this keyboard has no keyboard-light keys, so Control
-- with the screen-brightness keys (F1, F2) sets the keyboard light. Delete these lines to drop them.
o.bind("CTRL + XF86MonBrightnessUp", "Keyboard brightness up", "omarchy-brightness-keyboard up", { locked = true, repeating = true })
o.bind("CTRL + XF86MonBrightnessDown", "Keyboard brightness down", "omarchy-brightness-keyboard down", { locked = true, repeating = true })

-- Open the ChatGPT desktop app (or focus it if already running) instead of the
-- Claude Code terminal agent. `omarchy agent` still opens the TUI.
-- To go back to Claude, swap the comment on the two rebind lines below.
o.rebind("SUPER + SHIFT + CTRL + A", "ChatGPT", { focus = "chatgpt", launch = "chatgpt" })
-- o.rebind("SUPER + SHIFT + CTRL + A", "Claude", { focus = "com.anthropic.Claude", launch = "claude-desktop" })
