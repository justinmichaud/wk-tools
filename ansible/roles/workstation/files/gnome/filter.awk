# What `wk machine save` drops from a `dconf dump /`, being this machine's or this moment's alone: a Wi-Fi's 802.1X
# sections, the terminal's profile sections, the weather's location, and five keys of history.
/^\[/ { skip = /nm-applet/ || /Ptyxis.*Profiles/ || /org\/gnome\/shell\/weather/ }
skip { next }
/^(last-folder-path|welcome-dialog-last-shown-version|last-selected-power-profile|looking-glass-history|command-history)=/ { next }
{ print }
