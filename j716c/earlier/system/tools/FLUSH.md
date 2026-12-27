# What a small save asks the drive to do

**Do not remove Linux flushes to match a timing.** The recorded single-thread Linux 58 median of 6.98 ms is slower than the closest macOS comparison, 3.91 ms with a full persistence request. Older comparisons using plain macOS sync imply a much larger gap because they compare different guarantees. Read the [path and timing evidence](../syncpath/README.md) alongside [the local driver findings](flush.json).

## A narrower question for the driver

A static analysis of Apple's storage component can show where it has code to issue a flush. Can we infer from that code alone that an ordinary embedded save uses exactly one? **No.** The [Mac image catalogue](../../mac-reference/coverage.json) associates the archive UUID with J716c build 25G83. The 26B123 component has a different identity. [IOStorageFamily](https://github.com/apple-oss-distributions/IOStorageFamily/blob/main/IOBlockStorageDevice.h#L353-L372) supplies the public shape of the request. [Its options](https://github.com/apple-oss-distributions/IOStorageFamily/blob/main/IOStorage.h#L172-L254) distinguish per-operation force-unit access from synchronization barriers.

* The ordinary block device synchronization method directly constructs a flush command. The embedded controller's flush method does too. In both cases the named call is present in Craft's decompilation, in its call list, and in an independent decode of the direct call.
* The embedded synchronization method has two tests that can return success immediately. The other path transfers control indirectly. A zero in the direct-call graph alone would hide that distinction. The target of that transfer remains unidentified.
* Both embedded and ordinary I/O paths contain a call to build a write request. Only the embedded form has a direct call to the flush helper in these two bodies. There is a control path around the call. A nonzero value skips it. A partial data-flow check is consistent with a special case at block zero, conditional on register and stack provenance. There are 18 indirect calls in that method. The layout check does not prove the reason for the flush or establish which path APFS uses.
* A call site can be taken many times or never. [XNU documents persistence and ordering separately](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/bsd/man/man2/fcntl.2#L206-L245). APFS internals, the I/O dispatch selected on this machine and the firmware's acknowledgment behavior remain separate evidence gaps.

Linux 58 and 79 preserve the pre-commit ordering and post-write persistence conditions. With force-unit access disabled by the Apple driver quirk, the [block layer](https://www.kernel.org/doc/html/latest/block/writeback_cache_control.html) can issue an additional flush after a write. Several requests may share that work. The next comparison should count flushes and record both per-request and drive latency with a matched dataset, first on the working build. Keep the extra session checkpoint until cancellation and recovery are tested.

## Reproduce without a device

[Ordered transport](ordered.py) waits for a reply before submitting the next query. The initial multi-query exploratory requests sometimes failed. One batched Craft process aborted under its cap at 04:12 with no saved core. The cause is unconfirmed. The replacement ran twice against all seven selected functions under the same caps. It runs one function per isolated session. No private image content or decompilation is saved or sent away.

```sh
taskset -c 1 nice -n 19 prlimit --as=536870912 --cpu=40 --core=0 --fsize=8388608 -- python3 -IBS test_struct.py
taskset -c 1 nice -n 19 prlimit --as=536870912 --cpu=40 --core=0 --fsize=8388608 -- python3 -IBS flush.py | cmp - flush.json
```

[The checker](flush.py) counts only the selected direct calls and tests limited local control-flow shapes. Unknown instructions and returning calls fall through in this model. It does not resolve indirect calls or trace execution. Changes in the pinned component or the checks require a new review.
