# Four chains at 120 requests per second

This local candidate works only on the pinned service program. The original binary and repository stay intact. The source patch is in pace.patch. Use Bash to run build.sh in this directory to generate the two candidates in the private build tree. It verifies the original program and Vulkan host source first. Run only one benchmark at a time under the measured AC controller. All three builds use GCC's ordered loop option for the integer workload.

- A uses four independent submit and wait pairs. Each reuses one mapping.
- B allocates four separate spans. It records four independent chains in one command buffer, submits once and waits for the final fence.
- C records both possible layouts before the clock starts. It resubmits only a completed buffer. A small CPU change leaves the same work for the GPU.

Every request still copies four 4 MiB inputs. Each chain runs five dependent steps. The offset of each physical pair swaps on every completed request, so previous output left in a given region corresponds to the wrong salt. Each shader write retains its dependencies on the next read and the CPU consumer. No host access, remapping, fence reset or command pool reset can race an outstanding submission. The final fence is explicitly checked. This costs about 72 MiB of extra mapped scratch storage in the four-span variants.

Both candidates first exercise five possible submitted prefixes. They verify complete output spans, unchanged poison outside the submitted prefix, guards, and full reuse with swapped inputs following the drain. During the service test the same rotating sample is checked from each stage as in the original. The last chain gets a complete check every second. All four spans get a complete final check. The short trial cycles through all six permutations of A, B and C, including the input copies, verification and a six-second energy tail. The longer trials use the original 30 cycles of 45 seconds working and 15 seconds recovering. No application, driver or system library is replaced.
