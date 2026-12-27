# One visit to macOS

Automatic brightness needs a calibration file for this Mac's light sensor, and only macOS has it. The same visit can
measure idle battery power on macOS, for the first fair comparison with Linux. **Two minutes, or about 15 with the battery part.**

1. Save your work and shut down. Hold the power button until the startup options appear, choose **Macintosh HD**, then
   Continue. Do not choose "Always Use", so Linux stays the default. Skip any macOS update.
2. Open Terminal and run these two lines. The first asks for your macOS password.

   ```
   sudo diskutil mount disk0s3
   sudo bash /Volumes/EFI/eyelinux-mac/collect.sh
   ```

   It should end with "All done". If the first line fails, `diskutil list internal` shows the right name beside "EFI".
3. **Only if you have ten more minutes:** in System Settings, Displays, turn off automatic brightness and True Tone. Set the
   brightness near the middle, close other programs, unplug the charger, and run
   `sudo bash /Volumes/EFI/eyelinux-mac/collect.sh battery`. It records the brightness, so Linux can be measured at the same one.
4. Restart. Linux starts by itself. Then run `summit/rollout/mactrip/install.sh`. It installs the file and reads the sensor. No second restart.

The script changes nothing in macOS. It saves the calibration, power, voltage, brightness and the macOS version, but no name or serial number.

`./test.sh` runs everything with stand-ins for the Mac's commands (10 checks pass). **Not tested on a real Mac.**
Undo: `./install.sh undo`, and `sudo rm -r /boot/efi/eyelinux-mac`.
