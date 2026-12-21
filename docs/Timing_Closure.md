# Timing Closure Methodology

Adding pipeline stages fixes the biggest structural critical path, but on an FPGA you quickly hit a wall of secondary combinational paths and high-fan-out routing. Getting RV64IM over 100 MHz on an Artix-7 `-1` took both stage insertion and iterative RTL cleanup.

## Three-Step Loop

Every timing closure pass followed the same loop:

1. Run full Vivado implementation (`Flow_PerfOptimized_high` + `Performance_ExplorePostRoutePhysOpt`, incremental off) and read the post-route worst setup path.
2. Restructure the RTL to shorten that path without changing the pipeline stage structure.
3. Re-measure. Only insert a new pipeline stage once the remaining critical path is serially irreducible.

## 7-Stage RTL Optimization (`IM_7SP_BRAM` -> `IM_7SP_BRAM_Opt`)

Starting from the initial 7-stage BRAM RV64 SoC (`58.5 MHz` closed; constrained at `10 ns` to expose the bottleneck), Vivado reported a **16.1 ns** critical path inside the `EX` stage: **5.0 ns logic, 11.1 ns net delay**.

Routing made up **69%** of the total path delay. The main culprit was high-fan-out forwarding control signals fanning out across 64-bit cascaded multiplexers.

Thirteen RTL changes were applied one by one on RV64 (RV32 inherits 12 of them, since RV32 has no 32-to-64-bit word sign extension to defer). They fall into three buckets:

- **Forwarding network restructuring** (7 changes): flattening cascaded 4-level forwarding MUXs into a single one-hot OR level (cutting forwarding fan-out from 177 down to 88), dropping unused retire/CSR forwarding taps, and pre-registering forwarding payloads at the `BR`, `MEM`, and `WB` boundaries so opcode decoding is no longer inside the forwarding MUX path.
- **Pre-computation** (3 changes): moving logic to an earlier stage where its inputs are already sitting in registers (MMIO address comparison `MEM -> BR`, CSR address validation `ID -> IO`, and hazard signal pre-decode `EX -> ID`).
- **Deferral** (3 changes): deliberately pushing non-urgent logic one stage later where timing slack is comfortable (`Exception_Detector` `EX -> BR`, `JALR` target resolution `EX -> BR`, and RV64 ALU word sign-extension `EX -> BR`). Note that deferring `JALR` adds +1 cycle to jump latency (`4 -> 5` cycles on 7SP), which explains the small ~3% CPI bump in `IM_7SP_BRAM_Opt`.

The biggest single wins were:
- **MEM forwarding data pre-registration** (`-2.394 ns`): took MEM-stage opcode decode completely off the forwarding select path.
- **WB forwarding data pre-registration** (`-0.942 ns`)
- **One-hot forwarding MUX conversion** (`-0.739 ns`): dropped forwarding fan-out from 177 to 88.

### Cumulative Path Delay (RV64 7-Stage, 10 ns Constraint)

Note that a few individual steps show slightly higher net delay than the previous row because Vivado placement shifts from run to run; the overall drop is **29%** (`16.1 ns -> ~11.4 ns`).

| Category | Optimization | Logic (ns) | Net (ns) | Total (ns) |
|---|---|---:|---:|---:|
| | Initial 7-stage (`IM_7SP_BRAM`) | 5.0 | 11.1 | 16.1 |
| Forwarding | One-hot MUX conversion | 4.1 | 11.2 | 15.4 |
| Forwarding | Retire forwarding elimination | 4.9 | 10.1 | 15.0 |
| Forwarding | CSR forwarding elimination | 5.7 | 9.0 | 14.7 |
| Forwarding | BR forwarding pre-registration | 5.0 | 10.4 | 15.4 |
| Forwarding | MEM forwarding data pre-registration | 3.4 | 9.6 | 13.0 |
| Forwarding | WB forwarding data pre-registration | 4.5 | 7.6 | 12.1 |
| Forwarding | Encoded MUX restructuring | 3.2 | 9.2 | 12.4 |
| Pre-computation | MMIO comparison (`MEM -> BR`) | 5.4 | 6.6 | 12.0 |
| Pre-computation | CSR validation (`ID -> IO`) | 3.1 | 8.6 | 11.6 |
| Pre-computation | Hazard signal pre-decode (`EX -> ID`) | 3.1 | 8.8 | 11.9 |
| Deferral | Exception detection (`EX -> BR`) | 4.8 | 7.2 | 12.0 |
| Deferral | JALR resolution (`EX -> BR`) | 3.4 | 8.4 | 11.9 |
| Deferral | ALU word sign-extension (`EX -> BR`, RV64 only) | 2.8 | 8.5 | 11.4 |
| | **Final 7-stage (`IM_7SP_BRAM_Opt`)** | **2.8** | **8.5** | **~11.4** |

In closed SoC builds, these changes raised Fmax from **72.1 -> 91.3 MHz** (+27%) on RV32IM and **58.5 -> 81.1 MHz** (+39%) on RV64IM, while also *reducing* core LUTs by **17% (RV32)** and **13% (RV64)** and flip-flops by ~12–13%.

## Why `EXR` Was Still Needed for 100 MHz

After those 13 changes, the remaining path in `EX` had three pieces that cannot execute in parallel within a single cycle:

- Hazard detection: `~2 ns`
- Forwarding and operand MUXing: `~2 ns`
- 64-bit ALU: `~4 ns`

Add ~2.5 ns of clock skew/uncertainty/setup overhead on Artix-7 `-1`, and you hit a floor around `~10.5 ns`. Breaking past `10 ns` (`100 MHz`) required splitting operand selection from ALU execution by adding the **EXR** stage (`IM_8SP`).

## Key Takeaway: Stage Insertion vs. RTL Optimizations

The ablation variant `IM_8SP_withoutOpt` reveals something practical for anyone designing soft cores:

- On 7 stages (`IM_7SP_BRAM` -> `IM_7SP_BRAM_Opt`), the 13 RTL optimizations buy **+27% / +39% Fmax** and **+22.5% / +35.3% Dhrystone throughput**.
- On 8 stages (`IM_8SP_withoutOpt` -> `IM_8SP`), those exact same RTL optimizations only add **+7% Fmax** and **+4% throughput** (though they still save ~11% core LUTs).

Because both `EXR` and the RTL optimizations attack the same forwarding-to-ALU path, they largely substitute for each other rather than stacking. If you already plan to insert a deeper stage like `EXR`, settle the pipeline structure first before spending weeks hand-tuning RTL timing on the shallower stage.
