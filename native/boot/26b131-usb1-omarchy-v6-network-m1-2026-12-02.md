# Omarchy v6: bounded network follow-up, December 2, 2026

**Measured:** adding TCP streams did not increase throughput on the tested local
path. Saturated downloads substantially increased latency. This gives a useful
queueing/flow-control investigation target; it does not isolate an N1 defect.

The owner requested more data before returning from the active Linux session.
SSH still worked, the CPU cap remained 1992/1980/1992 MHz and the initial sensor
reading was about 46°C. No iperf3 or ethtool was installed. Original dependency-free
Python helpers exchanged synthetic data between the M5 and M1, entirely in RAM.
The TCP peer admitted only the already-authenticated target and bounded payloads;
the client had a 95-second watchdog. No profile, power-save, qdisc, TCP setting,
firmware or boot configuration was changed, and no packet capture was taken.

Five phases moved **640 MiB total in 40.51 seconds**. Each phase transferred
128 MiB: one stream, four streams, and finally two simultaneous opposite-direction
streams. The table is M5-relative; the last row counts both directions together.

| Phase | Aggregate throughput |
| --- | ---: |
| Receive, one stream | 123.66 Mbps |
| Receive, four streams | 117.48 Mbps |
| Transmit, one stream | 206.73 Mbps |
| Transmit, four streams | 189.82 Mbps |
| Simultaneous receive + transmit | 228.04 Mbps combined |

There is no demonstrated benefit from parallel streams in this one pass. Raw TCP
also remains in the general range of the [earlier HTTP measurement](26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md),
so a fixed HTTP-only limit is not supported. Python application-process CPU use
was 1.7–3.0% of one core on M5 and 1.5–10.5% on M1. These figures do not include
all kernel/softirq or radio-firmware processing and do not rule out those limits.

## Latency under load

Ten ICMP probes per target were sampled at idle and overlapping each transfer.
The targets were the LAN gateway and M1; addresses were discarded before storing
results. A probe can include a short post-transfer tail, so this is a short load
comparison rather than a sustained-latency distribution.

| Condition | Gateway mean / maximum | M1 mean / maximum |
| --- | ---: | ---: |
| Idle | 3.352 / 4.628 ms | 5.704 / 7.470 ms |
| Receive, one stream | 131.964 / 222.630 ms | 194.967 / 273.691 ms |
| Receive, four streams | 186.793 / 379.025 ms | 250.632 / 466.444 ms |
| Transmit, one stream | 17.754 / 43.969 ms | 30.844 / 98.879 ms |
| Transmit, four streams | 24.892 / 59.916 ms | 65.317 / 110.536 ms |
| Both directions | 59.009 / 131.425 ms | 147.756 / 269.608 ms |

**120 of 120 sampled ICMP probes returned.** That does not mean the TCP traffic
needed no recovery. M5 sender `TCP_INFO` counters totaled **296 retransmitted
segments**: four in the four-stream transmit phase and 292 during simultaneous
receive/transmit. The host-wide TCP retransmission delta was 299 and includes
SSH/control traffic. Receiver-side M5 counters do not measure the M1 sender's
retransmissions. `TCP_INFO`'s original field layout was checked against the running
environment's installed Linux UAPI header before parsing it.

Network-interface receive/transmit error and drop counters did not increase;
the preexisting receive-drop count stayed 468. TCP retransmission and interface
drop counters measure different events. No reconnect was performed or required.

## Configuration and interpretation

The Wi-Fi module file matches the fixed v6 digest `ba96f762…1d8b01f`.
The nmcli tool reports 1.58.1-2; wpa_supplicant reports 2.12. Wi-Fi power save was
already **off**, with a later signal reading of **−32 dBm**. PHY bitrate and N1
internal utilization were not provided by the collected interfaces. No chip busy
percentage or maximum Wi-Fi capacity is inferred from these transfers.

**Likely:** queues build during saturation somewhere in the shared M5 radio,
access-point, M1 radio or driver path. The gateway also slows during downloads,
which makes the M1 application alone an inadequate explanation. The exact queue,
firmware/driver behavior, access-point contribution and bottleneck remain Unknown.
One short test cannot distinguish them. The observed lack of stream scaling and
low application CPU use narrow the next investigation without proving a cause.

Temperature inputs were 45.712°C before and 46.931°C after; CPU ceilings were
unchanged. This follow-up did not continuously sample temperature or repeat the
earlier full-frequency experiment.

M5 next: inspect driver queue/flow-control accounting and retry behavior; obtain
usable PHY-rate/airtime statistics if the driver supports them; compare the same
path under macOS and, separately, against a wired LAN peer to reduce shared-radio
confounds. Keep settings unchanged when comparing hosts, and record any later
controlled configuration changes separately. Keep the safe CPU cap.

Sanitized measurements and configuration are under
[`benchmarks/results/linux-2026-12-02-omarchy-v6-network/`](../../benchmarks/results/linux-2026-12-02-omarchy-v6-network/).
The adjacent JSON includes per-flow counters, timing, bounds and limitations.
After collection, SSH became unreachable and its port was closed. The temporary
TCP peer was stopped, and the generated local session key pair and temporary
known-host entry were deleted. No service was rearmed. A later qdisc snapshot
could not be collected; the qdisc algorithm is not established by this report.
The original Lab-selection timestamp remains unverified; this was an explicitly
requested short extension, not proof of compliance with the original overall
duration limit. The owner confirms return to the usual Macintosh HD desktop and
Macintosh HD selected as the default in Startup Disk. The session is closed; no
SSH rearm, further test or independent post-return policy query was performed.
