# Job 100 — USB1 RAM-root sender rehearsal

Runs the rendered large-root sender end to end inside the isolated ARM64 guest, against
a simulated first stage. No USB, no device registry and no host share beyond the
read-only inputs. The host never executes the upstream code.

The guest takes the pinned upstream client sources, renders the sender with
[`usb1_ramroot.py`](../../tools/m1n1-client/usb1_ramroot.py) and executes it whole. The
upstream transport functions (`writemem`, `readmem`, `compressed_writemem`, the boot-blob
copy) are the real ones, extracted by digest. The peer is a sparse memory model that can
corrupt a write, drop the last acknowledgement or report another board.

| Case | Required outcome |
| --- | --- |
| `good` | One vector call. The staged bytes equal head, base root and tail. The image sits above the client heap on a 32 MiB boundary. |
| `corrupt-head`, `corrupt-base`, `corrupt-tail` | Readback mismatch, no vector call. |
| `wrong-board`, `live-secondary` | The upstream guard refuses, no vector call. |
| `small-ram`, `heap-above-ram` | No span for the image, no vector call. |
| `base-changed` | The kit no longer matches the base root's length, no vector call. |
| `lost-ack` | Exactly one vector attempt, non-zero exit. |

```sh
python3 -I -B virtualization/jobs/100-usb1-ramroot/run-host.py <fresh run name>
```

The run also executes the sender's unit tests in the guest. Results land in
`build/<run name>/job/out/`. A pass says the sender's logic holds against the model. It
says nothing about transfer time or the real first stage.
