# Headset microphone and the laptop speakers

When a call opens a Bluetooth headset's microphone, the headset changes mode and its output disappears for a moment. In a
lab test with stand-in outputs, sound went to the other output in 12 of 12 gaps of 60 ms or longer.
A small extra script prevented all 12. **Nobody has measured the gap with the owner's JBL Tune 670NC**, so nothing is installed.

**To find out (one minute):** connect the headset, choose it as the output, and run `./check.py`. It plays a quiet tone and opens
the headset's microphone three times. Nothing is recorded. It ends with "worth installing" or "leave it as it is".

`./check.py --test` passes, and it reads this Mac's sound graph correctly. The full check has never run with a headset.
