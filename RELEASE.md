# System Harbour v1.9.0-beta.37

This SteamOS beta adds an optional repair for supported V-Color DDR5 lighting when OpenRGB can see the graphics card but cannot access the motherboard bus used by the RAM.

Extract the entire SteamOS ZIP in Desktop Mode. Open **Install System Harbour**, then **Run System Harbour**.

## Restore RAM lighting

Open **Settings → Lighting → Automatic RGB setup**. Choose **Repair RAM RGB** or **Set up RGB automatically**. Review the access request and save your work before approving a live hardware scan. Check for both modules in the device list. A saved **Off** setting remains **Off**.

If both modules already work, **Keep RAM access after restart** can save the permission without running another scan.

The desktop administrator prompt authorises a persistent udev rule for one matching motherboard adapter. Other apps in the active local session can read and write to all devices on that bus. To revoke the rule, use **Remove RAM access** and restart the computer. Do this before uninstalling or rolling back if you want to remove the rule.

See the [compatibility matrix](Application%20Files/COMPATIBILITY.md) for the exact hardware match. This beta still needs native SteamOS testing of the repair, restart behaviour and physical LED response.
