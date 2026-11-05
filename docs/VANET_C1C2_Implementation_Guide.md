**IMPLEMENTATION GUIDE**

**Hardware-Normalised VDF and Black-Hole Attack Integration for
Sybil-Aware Secure Routing in Vehicular Ad Hoc Networks**

A step-by-step plan, from an empty folder to the final tables, written
in simple language. Every step lists its input, processing, output and
checks.

+-----------------------------------------------------------------------+
| **Base project**                                                      |
|                                                                       |
| AI-Driven Sybil Attack Detection and Secure Routing in VANETs         |
| (accepted at ICCSI 2026): certificate authentication, adaptive        |
| Verifiable Delay Function (VDF), suspicion score, CNN-LSTM            |
| verification, DQN routing, built on SUMO, Veins and OMNeT++.          |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **What this guide adds**                                              |
|                                                                       |
| **Contribution 1 (C1):** hardware-normalised VDF. The expected solve  |
| time is learned for each device, so slow but honest on-board units    |
| stop being flagged as Sybil.                                          |
|                                                                       |
| **Contribution 2 (C2):** black-hole and gray-hole attack integration. |
| A forwarding monitor, new detector inputs, a second detector output,  |
| and a routing policy that avoids dropping nodes, including nodes that |
| use several Sybil identities to attract traffic.                      |
+-----------------------------------------------------------------------+

Version 1.0, 5 November 2026

# Contents

  -----------------------------------------------------------------------
  **Part**      **What it contains**
  ------------- ---------------------------------------------------------
  **Part 0**    How to use this guide: reading a step, conventions,
                scope.

  **Part 1**    The project at a glance: the problem, what is new, the
                pipeline, the attack scenarios, the design decisions, and
                the defects to fix first.

  **Part 2**    Steps 0 to 16: the implementation, in order. Steps 2 to 6
                build C1. Steps 8 and 9 build C2. Steps 10 to 13 join
                everything.

  **Appendix    Symbols and parameters (one master table, used
  A**           everywhere).

  **Appendix    Index of all equations.
  B**           

  **Appendix    Worked numeric example of the normalisation.
  C**           

  **Appendix    Code snippets that were run and tested (benchmark and
  D**           calibration fit).

  **Appendix    Master checklist, risks and limits, mapping from steps to
  E**           paper sections, glossary.
  -----------------------------------------------------------------------

# Part 0. How to use this guide

## 0.1 What this document is

This is the base document for implementing the project. It is not a
paper. It tells you what to build, in which order, with which formulas
and numbers, and how to know that each piece works. When you later write
the journal paper, every section can be drafted from the matching step
(Appendix E has the mapping).

Everything is written so that two people reading it would build the same
thing. All symbols, equation numbers and parameter values come from one
master list, so they are the same in every step.

## 0.2 How to read a step

Each step in Part 2 has the same layout:

  -----------------------------------------------------------------------
  **Block**         **What it answers**
  ----------------- -----------------------------------------------------
  **In plain        The idea in two or three simple sentences.
  words**           

  **Purpose**       Why this step exists and what it gives the next step.

  **Input**         The files, numbers and earlier outputs you need
                    before you start.

  **Processing**    What to do, in order, with the formulas (each has a
                    number such as E7).

  **Output**        The files or values that this step must produce, with
                    names.

  **Done when**     Checks you can run to prove the step is correct. Do
                    not go to the next step before these pass.

  **Common          Errors that are easy to make.
  mistakes**        
  -----------------------------------------------------------------------

## 0.3 Conventions

-   **Formulas** are written in one line of plain text, for example Ta =
    C + R. A subscript is written with an underscore (T_ss), a power
    with a caret, and clip(x, 0, 1) means min(1, max(0, x)). This form
    can be copied straight into code.

-   **Equation numbers** (E1, E2, and so on) are fixed. Appendix B lists
    them all. In the paper you will renumber them.

-   **Defaults.** A value marked as a default is my proposal. It is
    chosen to be reasonable and consistent, and you may change it, but
    change it in the one place where it is defined (Appendix A and the
    config file of Step 0) and nowhere else.

-   **Keep existing code.** Wherever the base project already implements
    something (the 13 raw features, the 10 Layer-1 columns, the adaptive
    difficulty), this guide restates it for consistency. If the existing
    code differs from the restatement, keep the existing behaviour and
    update the restatement here, so that the new results stay comparable
    with the conference paper.

-   **Identity and vehicle.** A physical vehicle is a real car with one
    radio. An identity is a pseudonym it uses. A genuine vehicle uses
    one identity. A Sybil attacker uses several. Labels belong to
    identities; hardware belongs to vehicles.

-   **Ground truth** (true labels, true device speed, attacker type) is
    written to separate columns and used only for labels and for
    evaluation. It must never become a model input.

## 0.4 Scope

This guide covers two research gaps from the conference paper's future
work: the hardware-normalised VDF (C1) and the black-hole attack
integration (C2). The other gaps (learned fusion weights, adaptive
adversaries, real datasets, other routing agents, wormhole, denial of
service, message falsification) are not part of this guide and should
stay out of it, so that the work remains one clear project.

+-----------------------------------------------------------------------+
| **A decision for you: one paper or two**                              |
|                                                                       |
| Earlier you planned a journal paper with only the black-hole          |
| extension. This guide implements both C1 and C2, so it is bigger.     |
| There are two sensible ways to use it: (a) one paper with both        |
| contributions, and a 2 × 2 ablation (Step 14, E4) that shows each one |
| separately, or (b) two papers, one per contribution, using the same   |
| simulation and dataset. Steps 0 to 7 are shared either way. Decide    |
| before you write the paper, not before you start the simulation.      |
+-----------------------------------------------------------------------+

# Part 1. The project at a glance

## 1.1 The problem in plain words

**Vehicles talk to each other.** In a vehicular ad hoc network (VANET),
cars broadcast their position and speed every second and pass data
packets along to each other. Safety applications trust this information.

**A Sybil attack** is when one car pretends to be many. It uses several
pseudonyms (temporary identities that exist to protect driver privacy)
at the same time, so it looks like a crowd and can mislead the cars
around it.

**The base project** catches this with several layers. The first is a
time puzzle: a Verifiable Delay Function (VDF) is a task that takes a
known number of sequential steps and cannot be sped up by running it in
parallel. A car with one processor that has to solve several puzzles for
several identities at once is slower than it should be. Because of that,
the solve time is a clue. Other layers check whether the claimed motion
is physically possible, whether beacon timing is regular, and how many
past warnings an identity has. A neural network (CNN-LSTM) double-checks
the suspicious ones, and a reinforcement-learning router (DQN) then
avoids blacklisted cars.

**Problem 1 (C1): the clue assumes all cars have the same computer.**
The base project compares the solve time with one fixed expected time. A
genuine car with a slower on-board unit (OBU) takes longer for honest
reasons and looks like a Sybil attacker. These are false positives, and
they get worse in a fleet with many older devices. The fix is to measure
each device once, at registration, and compare each solve time with that
device's own expected time.

**Problem 2 (C2): a car that is genuine to the identity checks can still
be harmful.** A black-hole attacker accepts packets and silently drops
them. A gray-hole attacker drops only some. Such a car can hold a valid
certificate and pass every identity check, so Layer 1 never sees it. A
Sybil attacker can make it worse: with many identities at one place, it
appears as many attractive next hops, so more traffic is sent into the
drop. The fix is to watch whether a car actually forwards the packets it
was given, and to feed that evidence into detection, trust and routing.

## 1.2 The base system in one table

  -----------------------------------------------------------------------
  **Layer**      **What it does (base paper)** **What changes here**
  -------------- ----------------------------- --------------------------
  Certificate    Registers vehicles, issues    Also stores the device
  Authority (CA) keys, certificate and         profile key (the long-term
                 pseudonyms.                   certificate id). Step 5.

  Adaptive VDF   Fog node sends a puzzle with  **C1.** Te is computed per
                 difficulty T from density,    device from a calibration
                 speed and threat level. Solve profile. Steps 4 to 6.
                 time Ta is compared with an   
                 expected time Te.             

  Suspicion      Four scores (VDF, spatial,    Unchanged, except that the
  score          temporal, history) are fused  VDF score comes from the
                 with count-based Softmax      new Te. Step 7.
                 weights. A median + MAD       
                 threshold decides.            

  CNN-LSTM       Checks flagged identities     **C2.** Six new inputs,
                 over a window of W = 7        two outputs (Sybil and
                 beacons and outputs a Sybil   black-hole). Step 12.
                 probability.                  

  Blacklist and  Blacklists confirmed Sybil    **C2.** Uses P_mal, which
  trust          identities. Trust decays      includes the black-hole
                 toward 1 − P_sybil.           probability. Step 12.

  DQN routing    Chooses the next hop from a   **C2.** State of 11
                 state vector of nine values.  values, new reward terms.
                                               Step 13.
  -----------------------------------------------------------------------

## 1.3 What each contribution must show

  ---------------------------------------------------------------------------
             **Claim to prove**                **Main evidence (Part 2, Step
                                               14)**
  ---------- --------------------------------- ------------------------------
  **C1**     Normalising the solve time by     E1: false positive rate by
             device capability reduces false   device class, fairness gap,
             positives on slow genuine         AUC of the VDF score, on
             devices, without losing the       fleets with 1, 2 and 3 device
             ability to detect Sybil           mixes. E6: robustness to noise
             attackers.                        and cheating.

  **C2**     Forwarding evidence lets the      E2: detection by drop
             system detect black-hole and      probability and attacker
             gray-hole vehicles, including     ratio. E3: delivery under
             Sybil-assisted ones, and the      attack against four routers.
             black-hole-aware router keeps the 
             packet delivery ratio high.       

  **Both**   The two contributions work        E4: 2 × 2 ablation (base, +C1,
             together and each one adds        +C2, +C1+C2).
             something on its own.             
  ---------------------------------------------------------------------------

## 1.4 The pipeline

Figure 1 shows the ten steps of the data flow. Grey boxes already exist
in the base project. Blue boxes are C1. Orange boxes are C2. Note that
the simulation (Step 1) only generates logs. All detection, trust,
blacklisting and routing evaluation run afterwards, in Python, over
those logs, in time order, as the fog node would run them. This is
faster, repeatable, and lets the four VDF methods be compared on exactly
the same events.

[Figure not included in the Markdown copy. See the Word file.]

*Figure 1. The pipeline. Grey: existing parts of the base system. Blue:
hardware-normalised VDF (C1). Orange: black-hole integration (C2).*

## 1.5 Attack scenarios and labels

Every identity gets two labels, one per attack type, written to the
ground-truth columns. A third label says whether it is malicious in
either way.

  ---------------------------------------------------------------------------------------------------
  **Scenario**   **Who**          **Identities   **Drops data?** **y_sybil**   **y_bh**   **y_mal**
                                  per vehicle                                             
                                  (k)**                                                   
  -------------- ---------------- -------------- --------------- ------------- ---------- -----------
  **S0**         Genuine vehicle  1              No              0             0          0

  **S1**         Sybil only       2, 3 or 5      No              1             0          1

  **S2**         Black-hole or    1              Yes, with       0             1          1
                 gray-hole only                  probability p                            

  **S3**         Sybil-assisted   2, 3 or 5      Yes, with       1             1          1
                 black-hole                      probability p                            
                                                 (all                                     
                                                 identities)                              
  ---------------------------------------------------------------------------------------------------

Two facts shape everything that follows. First, an S2 vehicle passes
Layer 1 as genuine, because it solves its puzzle normally with a single
identity. Only its forwarding behaviour reveals it. Second, an S1 or S3
vehicle is visible to the VDF layer only if it solves several puzzles
concurrently on too few processor cores (E17, Step 6). An attacker with
enough cores is invisible to the VDF layer and must be caught by the
other layers. This is a real limit and the paper should say it.

## 1.6 Design decisions

These choices keep the project consistent. If you disagree with one,
change it here first and then adjust the steps that use it (last
column).

  ----------------------------------------------------------------------------
  **\#**   **Decision**                **Why**                   **Used in**
  -------- --------------------------- ------------------------- -------------
  D1       Both C1 and C2 are          Shows each contribution   Step 14
           implemented, with a 2 × 2   alone and together.       
           ablation.                                             

  D2       The simulation only         Fast, repeatable, and the Steps 1, 7,
           generates logs. Detection,  four VDF methods can be   9, 12, 13
           trust, blacklisting and     compared on the same      
           routing run offline in      events.                   
           Python, in time order.                                

  D3       VDF solve time in the       Simulated time does not   Steps 2, 4
           simulation is modelled (E4  advance during real       
           to E7), not computed by     computation. The model    
           real squarings. Real        makes the effect of       
           squarings are used only     hardware controllable.    
           once, to measure t_ref and                            
           device speed ratios.                                  

  D4       Calibration is done once    If every pseudonym        Step 5
           per long-term certificate,  calibrated separately and 
           in isolation, one puzzle at at once, a Sybil attacker 
           a time. Pseudonyms inherit  would calibrate as slow   
           the profile.                and hide.                 

  D5       Four expected-time methods  CLS shows why             Steps 6, 14
           are compared: FIX (base),   self-declared hardware is 
           CLS (declared class), CAL   weak. ORC is the upper    
           (proposed calibration), ORC bound.                    
           (oracle: true speed).                                 

  D6       Black-hole evidence is a    Channel loss and          Step 9
           forwarding ratio, corrected congestion also lose      
           for link quality, seen by   packets. The correction   
           the sender (overhearing)    keeps honest nodes from   
           and pooled at the fog node. being blamed.             

  D7       One CNN-LSTM with two       Keeps the base            Step 12
           sigmoid outputs (P_S, P_B). architecture and flow.    
           Layer-1 gating is extended  Only the input and output 
           with a black-hole gate.     widths change.            

  D8       Blacklisting and metrics    Labels are                Steps 11, 12
           are at identity level.      identity-level. A         
                                       physical-level revocation 
                                       is an extension, not part 
                                       of this paper.            

  D9       Routing is trained and      A 15-hop journey lasts    Step 13
           tested in a replay          well under a second, so   
           environment built from      the topology barely       
           logged snapshots, with the  changes. The router sees  
           topology fixed during one   claimed state but         
           journey.                    outcomes follow true      
                                       behaviour.                

  D10      Data are split by           Pseudonyms of one         Step 11
           simulation seed             attacker must never be on 
           (environment) and grouped   both sides of the split.  
           by physical vehicle.                                  
  ----------------------------------------------------------------------------

## 1.7 Defects to fix before anything else

Your review of the N = 100 dataset and my reading of the conference
paper found the following. Fix them in Step 0, because everything after
depends on them.

  ----------------------------------------------------------------------------
  **\#**   **Defect**              **Why it matters**   **Fix**
  -------- ----------------------- -------------------- ----------------------
  X1       dist_to_rsu was         Distances to the     Use one frame. Convert
           computed in the OMNeT++ RSUs are wrong, so   RSU positions to the
           coordinate frame        every feature built  SUMO frame and check
           instead of the SUMO     from them is wrong.  one vehicle by hand
           frame.                                       (Step 1).

  X2       The VDF layer was       The VDF score was    Implement the solver
           inactive: a fog         always zero, so the  model (Step 4) so that
           fallback set Ta equal   layer contributed    Ta is produced by the
           to Te.                  nothing and C1 could vehicle and differs
                                   not be tested.       from Te.

  X3       The paper's equation    Two definitions of   Use E15 everywhere,
           for the VDF score       one quantity.        which is the Algorithm
           (min(1, \|Ta − Te\| /                        2 form with a
           (Te + ε))) does not                          tolerance.
           match Algorithm 2                            
           (tolerance of 5                              
           percent).                                    

  X4       The split by vehicle ID Leakage that         Split by seed and
           can put pseudonyms of   inflates the         group by physical
           the same attacker in    results.             vehicle (Step 11).
           train and test.                              

  X5       The standalone CNN-LSTM Two very different   Define the baselines
           was 0.826 F1 in         numbers for nearly   once (Step 14) and use
           cross-validation but    the same model.      the same split for
           about 0.586 as the                           all.
           "existing" baseline in                       
           the main table.                              

  X6       In the ablation, "Layer The headline claim   Run the ablation again
           1 only" and "Temporal   is not supported by  on the regenerated
           only" had higher F1     the ablation.        data with seeds and
           than the full pipeline.                      tests. Report what you
                                                        find.
  ----------------------------------------------------------------------------

# Part 2. Step-by-step implementation

Do the steps in order. A step is finished only when its "Done when"
checks pass. Steps 2 to 6 build C1 (blue), Steps 8 and 9 build C2
(orange). Steps 0, 1, 3, 7 and 10 to 16 are shared.

## Step 0. Freeze the base project and prepare the workspace

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Before adding anything new, save the project exactly as it is, write  |
| down every tool version, and fix the known defects. Then every new    |
| result can be compared with the old one.                              |
+-----------------------------------------------------------------------+

**PURPOSE**

Make the work repeatable and keep the conference results reproducible.
Fix defects X1 to X6 (Part 1.7) so that new work does not build on wrong
data.

**INPUT**

-   The existing project (vanet_sybil_detection_new) and the workspace
    backup zip you already made.

-   The conference paper (for the numbers to stay comparable with).

-   The tools: OMNeT++ 6.0.2, SUMO 1.20.0, Veins 5.3.1, INET, Python
    with NumPy, pandas, scikit-learn and TensorFlow or PyTorch.

**PROCESSING**

1\) Copy the backup zip to a second location (another drive or cloud)
and check that it opens.

2\) Put the project under version control: git init, commit, and tag the
commit v0-base.

3\) Write versions.txt with the exact version of every tool and library,
the operating system, and the CPU and RAM of the machine.

4\) Create the folder layout of Step 16 and the file config.yaml. Put
every parameter of Appendix A in it, with the default values. All code
reads parameters from this file. No number from Appendix A may appear
inside code.

5\) Define the seed list: seeds 1 to 10 for all new campaigns (the
conference paper used 32 seeds with a different purpose, so do not mix
them).

6\) Create a defects.md file and fix X1 to X6 as described in Part 1.7.
X1 and X2 are fixed in Steps 1 and 4. X3 is fixed by using one
definition of the VDF score (E15). X4 to X6 are fixed in Steps 11 and
14.

7\) Run the base pipeline once on a single seed and save its output as
baseline_seed01.csv. This is the reference for the regression check
below.

**OUTPUT**

-   A tagged repository, versions.txt, config.yaml, defects.md, and
    baseline_seed01.csv.

**DONE WHEN**

-   Checking out the tag v0-base on a clean folder and re-running the
    base pipeline on seed 1 reproduces baseline_seed01.csv (same rows,
    same columns, same values within floating-point tolerance).

-   config.yaml contains every parameter of Appendix A and a search of
    the code finds no hard-coded copy of them.

**COMMON MISTAKES**

-   Changing the base code before tagging it. Tag first.

-   Keeping parameters in several places. One config file only.

## Step 1. Build the simulation environment

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Create a small town grid in SUMO with moving cars, three roadside     |
| units with ids 0, 1 and 2, and a fog node behind them. The simulation |
| will only record what happens. All the intelligence is added later.   |
+-----------------------------------------------------------------------+

**PURPOSE**

Produce realistic, moving traffic in which every row of the dataset
comes from the simulation. Fix defect X1 (distance frame).

**INPUT**

-   SUMO, Veins and OMNeT++ installed (Step 0).

-   Parameters: grid size, number of vehicles N ∈ {50, 100, 150, 200,
    250, 300}, simulation time 600 s with a 60 s warm-up, beacon
    interval 1 s, radio range 300 m, three RSUs.

**PROCESSING**

1\) Road network. Create a square grid of streets in SUMO. A grid of 6 ×
6 junctions with 250 m between them (about 1.25 km × 1.25 km), 13.9 m/s
speed limit and traffic lights, is a good start.

  -----------------------------------------------------------------------
  netgenerate \--grid \--grid.number=6 \--grid.length=250
  \--default.speed=13.9 \--tls.guess -o grid.net.xml

  -----------------------------------------------------------------------

2\) Traffic. For each seed and each N, generate random trips so that the
number of vehicles in the network is stable and close to N after the
warm-up. Check it. If it is more than 5 percent away from N, change the
insertion period and try again.

  -----------------------------------------------------------------------
  python \$SUMO_HOME/tools/randomTrips.py -n grid.net.xml -e 600 -p
  \<period\> \--seed \<seed\> -r routes\_\<seed\>\_\<N\>.rou.xml

  -----------------------------------------------------------------------

3\) Roadside units. Place three RSUs with ids 0, 1 and 2 so that their
300 m circles cover at least 90 percent of the road length. Compute the
coverage with a small script and save the number. Put every RSU position
in the SUMO frame, not the OMNeT++ frame.

4\) Fog node. Add one fog node module connected to all three RSUs by a
wired link with a fixed delay of 2 ms (default). It receives puzzle
responses, beacon summaries and forwarding reports, and writes the logs
of Step 10.

5\) Radio. Use IEEE 802.11p at 5.9 GHz. Set transmit power and
thresholds so that the nominal range is 300 m. Test the range with a
fixed pair of vehicles at 100, 200, 300 and 350 m and write the
reception ratio of each distance to the log.

6\) Beacons. Every identity sends one beacon per second (default) with a
timestamp, claimed position and claimed speed. The window length W = 7
is counted in beacons. The forwarding window W_f = 10 s is the same as
10 beacons.

7\) Coordinates (fix of X1). Every distance in every log must be
computed in the SUMO frame, using the Veins coordinate conversion for
any value that starts in OMNeT++. Check one vehicle by hand: take its
logged position and the RSU position, compute the distance yourself, and
compare with the logged dist_to_rsu.

8\) Logging. Write one raw log per run: beacons, puzzle events,
data-packet hops, link quality, and the true positions. Do not compute
scores in the simulation, except the threat level L_n of Step 4.

**OUTPUT**

-   grid.net.xml, route files per seed and N, omnetpp.ini template, RSU
    positions, coverage report, range test table, raw logs per run.

**DONE WHEN**

-   The vehicle count after warm-up is within 5 percent of N for every
    (seed, N).

-   RSU coverage is at least 90 percent of road length. The RSU ids are
    0, 1, 2.

-   The range test shows a clear drop in reception between 300 and 350
    m.

-   The hand-computed dist_to_rsu matches the logged value to within 1
    m.

**COMMON MISTAKES**

-   Placing RSUs in OMNeT++ coordinates and vehicles in SUMO
    coordinates. This is exactly defect X1.

-   Using a different beacon interval in the simulation than the one the
    windows assume.

## Step 2. Model hardware differences (C1)

+-----------------------------------------------------------------------+
| **Contribution 1**                                                    |
|                                                                       |
| Steps 2 to 6 build the hardware-normalised VDF.                       |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Real cars carry different computers. We split them into three classes |
| (fast, medium, slow), measure how fast a real machine does the puzzle |
| work, and then give every simulated vehicle a speed that follows from |
| its class.                                                            |
+-----------------------------------------------------------------------+

**PURPOSE**

Create a believable and controllable mix of devices, and obtain t_ref,
the time of one puzzle step on the reference device, from a real
measurement.

**INPUT**

-   One to three real devices (your laptop, and if you can, a Raspberry
    Pi or a phone) to benchmark.

-   The benchmark script of Appendix D, Snippet 1.

-   The modulus size n_bits = 2048 (default).

**PROCESSING**

1\) Run the benchmark on each device. It performs T = 1500 sequential
modular squarings with a 2048-bit modulus, repeats this seven times, and
returns the median time of one squaring in microseconds.

2\) Define the reference. The fastest device is class H, and its time
per squaring is t_ref. For a device d, the speed factor is s_d = t_ref /
t_d.

3\) Fix the three class profiles. If you measured at least two different
devices, use the measured speed ratios for s. If you could measure only
one, use the defaults below and say in the paper that the ratios are
assumed, not measured.

-   Class H (modern multi-core): s = 1.0, c = 4 usable cores.

-   Class M (mid-range): s = 0.5, c = 2 cores.

-   Class L (older or low-cost): s = 0.25, c = 1 core.

4\) Fix the fleet mixes (the share of H, M, L among all vehicles):
**Mix-0** = 100, 0, 0 percent (the world of the base paper), **Mix-1** =
30, 40, 30 percent, **Mix-2** = 20, 30, 50 percent (an older fleet).

5\) Give every physical vehicle a device class drawn from the mix, and a
hidden true speed s_v = s_class × exp(Z) with Z \~ Normal(0, σ_dev²) and
σ_dev = 0.10 (no two units are identical). Save true_speed_factor and
device_class_true in the ground-truth file only.

6\) Save the class table as device_classes.csv with the columns class,
s, c, and the measured or assumed flag.

**OUTPUT**

-   device_classes.csv and a note of the measured t_ref, n_bits, and the
    device names.

-   The rule for drawing classes and hidden speeds (used in Step 3).

**DONE WHEN**

-   Across 1,000 simulated vehicles, the class shares are within 3
    points of the chosen mix.

-   The benchmark time per squaring is stable: the seven repeats differ
    by less than 10 percent from the median.

**COMMON MISTAKES**

-   Mixing up the class (what the device is) with the hidden true speed
    (how fast this particular unit is). Both are ground truth, and
    neither is visible to the fog node.

-   Benchmarking with a different modulus size from the one used later.

## Step 3. Create vehicles, identities and attackers

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Decide, for every run, which cars are honest, which are Sybil         |
| attackers, which drop packets, and which have both behaviours. Write  |
| the answer to a hidden table that is used only for labels.            |
+-----------------------------------------------------------------------+

**PURPOSE**

Put the attack scenarios S0 to S3 into the simulation and produce the
ground truth for labels.

**INPUT**

-   N, the attacker ratio ρ (default 0.20, grid values 0.05, 0.10, 0.20,
    0.30), the scenario mix, k values, drop probability p, the class
    mix.

-   The class and speed rule of Step 2.

**PROCESSING**

1\) Number of attacking vehicles: n_att = round(ρ × N). Choose them at
random without replacement, per seed.

2\) Assign a scenario to each attacker. In mixed runs the default shares
are S1 = 0.25, S2 = 0.25, S3 = 0.50. In single-scenario runs (grids of
E2 and E3) all attackers have the same scenario.

3\) Genuine vehicles (S0) use one identity for the whole run and never
solve more than one puzzle at a time.

4\) Sybil vehicles (S1 and S3). Draw the number of identities k from {2,
3, 5} with equal probability. Each identity beacons from the same
physical position. Unless the base simulation already defines this
behaviour, use: the claimed position is the true position plus a random
offset inside a circle of radius 30 m, drawn again at every beacon; the
claimed speed is the true speed plus Normal(0, 2 m/s) noise; the beacon
of identity j is sent at the nominal time plus a random delay uniform in
\[0, 0.2 s\] × (j − 1), because one radio cannot send all beacons at the
same instant.

5\) Black-hole and gray-hole vehicles (S2 and S3). Each has a drop
probability p. In grid runs p is fixed per run (0.3, 0.5, 0.7 or 1.0).
In mixed runs p is drawn uniformly from these four values for each
attacker. The drop applies to data packets only (not to beacons, not to
puzzle responses). In S3 all identities of the vehicle drop.

6\) Attackers draw their device class from the same mix as the honest
vehicles. They are not special.

7\) Write attackers.csv per run: physical vehicle id, identity ids, k,
scenario, p, device class, true speed factor. Derive the labels: y_sybil
= 1 if the vehicle has k ≥ 2, y_bh = 1 if it drops (p \> 0), y_mal =
max(y_sybil, y_bh).

**OUTPUT**

-   attackers.csv for every run (ground truth only).

-   Label columns y_sybil, y_bh, y_mal and the scenario id, attached to
    every identity in Step 10.

**DONE WHEN**

-   The number of attackers is round(ρ × N) in every run.

-   In mixed runs the scenario shares are within 5 points of 0.25 / 0.25
    / 0.50 when averaged over seeds.

-   The k values are about equally spread over 2, 3 and 5.

-   The label table matches the scenario table in Part 1.5 for all four
    scenarios.

**COMMON MISTAKES**

-   Giving the attacker a better or worse class than the honest cars.
    The class must come from the same mix.

-   Labelling a Sybil-only vehicle (S1) as a black-hole. Dropping is not
    part of S1.

## Step 4. Issue and solve VDF puzzles in the simulation

+-----------------------------------------------------------------------+
| **Contribution 1**                                                    |
|                                                                       |
| This step fixes defect X2 (the VDF layer was inactive) and produces   |
| the real solve times Ta that C1 depends on.                           |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| The fog node sends a puzzle. The vehicle "solves" it after a delay    |
| that depends on how fast its computer is, how busy it is, and how     |
| many puzzles it is solving at once. The fog node measures the time    |
| from sending to receiving.                                            |
+-----------------------------------------------------------------------+

**PURPOSE**

Produce a Ta for every puzzle that behaves like a real device, so that
slow honest cars and Sybil attackers have different, measurable
footprints.

**INPUT**

-   The VDF definition: E1 with the challenge E2.

-   Device classes and hidden speeds (Step 2), identities and k (Step
    3), t_ref.

-   Density, speed and threat level per RSU area, for the adaptive
    difficulty.

**PROCESSING**

1\) The VDF itself. The vehicle must compute y by T sequential
squarings. This cannot be sped up by parallel computation, which is why
the time carries information. The challenge x is tied to the fog node,
the vehicle, the time and a random number, so it cannot be reused.

  -------- -----------------------------------------------------------------
  **E1**   y = x\^(2\^T) mod n_RSA

  -------- -----------------------------------------------------------------

  -------- -----------------------------------------------------------------
  **E2**   x = H( FID ‖ VID ‖ TS ‖ RN )

  -------- -----------------------------------------------------------------

2\) Adaptive difficulty (this is the base paper's Algorithm 1, kept as
is). D_n is the vehicle density in the RSU area divided by N_max = 300,
S_n is the mean speed divided by v_max = 13.9 m/s, and L_n is the threat
level: the share of identities in the area whose spatial score was above
0.5 in the last 60 s. L_n is computed by the fog node from beacons only.
It uses no labels and no VDF score, so there is no circular dependence.

+-----+----------------------------------------------------------------+
| **E | factor = clip( 0.45·D_n + 0.35·L_n + 0.20·(1 − S_n), 0, 1 )    |
| 3** |                                                                |
|     | T = round( 500 + 2500 · factor )                               |
+-----+----------------------------------------------------------------+

3\) Issue puzzles. Each RSU broadcasts one common puzzle every 10 s, and
an extra puzzle is sent when an identity makes a communication request.
Record the sending time.

4\) Solver model. When identity i of vehicle v receives a puzzle with
difficulty T, it answers after the compute time C_i. The load factor u_i
models background activity and is slightly random. The slowdown factor
κ_i is the number of puzzles that vehicle v is solving at that moment
(including this one, written k_conc), divided by its cores c_v, never
less than 1. For an honest vehicle k_conc is 1, so κ is 1. For a Sybil
vehicle with k identities that answer at once, k_conc = k.

  -------- -----------------------------------------------------------------
  **E4**   u_i = exp( Z_i ), Z_i \~ Normal( 0, σ_L² )

  -------- -----------------------------------------------------------------

  -------- -----------------------------------------------------------------
  **E5**   κ_i = max( 1, k_conc,i / c_v )

  -------- -----------------------------------------------------------------

  -------- -----------------------------------------------------------------
  **E6**   C_i = κ_i · u_i · ( t_ref / s_v ) · T_i

  -------- -----------------------------------------------------------------

5\) The fog node measures the response time Ta. It contains the compute
time C_i and the round-trip delay R_i of the network (wireless hop, RSU,
wired link, queues), which OMNeT++ measures. Do not model R_i by hand.

  -------- -----------------------------------------------------------------
  **E7**   Ta_i = C_i + R_i

  -------- -----------------------------------------------------------------

6\) Timeout and missing answers. If no answer arrives within T_out = 2
s, record Ta = 2 s and set no_response = 1. The VDF score of such an
event is 1.

7\) Log every puzzle in vdf_events.csv: run, identity, physical vehicle,
T, send time, receive time, Ta, valid flag, no_response.

8\) Why not run real squarings in the simulation? Simulated time does
not move while real code runs, so a real computation would not delay the
answer. The model keeps the cause (cores, speed, concurrency) explicit.
Real squarings are used once, in Step 2.

**OUTPUT**

-   vdf_events.csv with Ta, T, identity and vehicle for every puzzle.

**DONE WHEN**

-   Ta is always greater than zero and differs between device classes at
    the same T.

-   For one honest vehicle, Ta grows almost linearly with T (plot Ta
    against T).

-   For Sybil vehicles with k \> c_v, the median Ta is about κ times the
    honest Ta of the same device class.

-   The old fallback (Ta = Te) is removed from the code. Search for it.

**COMMON MISTAKES**

-   Letting the fog node compute Ta from Te. Ta must come from the
    vehicle model and the network.

-   Forgetting that the concurrency effect needs the puzzles of all
    identities of one vehicle to be active at the same time.

## Step 5. Build the device profile by calibration (C1 core)

+-----------------------------------------------------------------------+
| **Contribution 1**                                                    |
|                                                                       |
| This is the main new idea of C1.                                      |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Each vehicle solves a few small puzzles once, one at a time, when it  |
| registers. The fog node draws a straight line through the points      |
| (puzzle size, time). The slope is how fast the device is. The         |
| intercept is the network delay. From then on the fog node knows what  |
| time is normal for this particular device.                            |
+-----------------------------------------------------------------------+

**PURPOSE**

Learn, for every vehicle, its own expected solve time as a function of
the difficulty T, and its own noise level, without trusting what the
vehicle claims about its hardware.

**INPUT**

-   Calibration puzzles T_cal ∈ {100, 200, 400}, each sent twice, so
    m_cal = 6 (default).

-   The vehicle's long-term certificate id (known to the CA and the fog
    node).

-   The solver model (Step 4) with κ = 1.

**PROCESSING**

1\) When to calibrate. At registration, when the vehicle first meets an
RSU, before any pseudonym is active. Calibrate again every 300 s
(default) to follow changes. The vehicle is calibrated alone and one
puzzle at a time, under its long-term certificate, so it cannot solve
several at once. This is decision D4. All pseudonyms of the vehicle use
the same profile.

2\) Fit a line through the six points (T_j, Ta_j) by least squares. a_v
is the time per squaring of this device (slope), r_v is the network
round trip (intercept) and σ̂\_v is the typical size of the noise
(residual spread). T̄ and Ta̅ are the means of the six T and Ta values.

+-----+----------------------------------------------------------------+
| **E | a_v = Σ_j ( T_j − T̄ )( Ta_j − Ta̅ ) / Σ_j ( T_j − T̄ )²          |
| 8** |                                                                |
|     | r_v = Ta̅ − a_v · T̄                                             |
|     |                                                                |
|     | σ̂\_v = sqrt( Σ_j e_j² / ( m_cal − 2 ) ), e_j = Ta_j − ( a_v ·  |
|     | T_j + r_v )                                                    |
+-----+----------------------------------------------------------------+

3\) Safety rules. The fit is valid only if all six answers arrived, a_v
\> 0 and σ̂\_v is less than half of the mean Ta. Clip r_v to the range
\[0, 0.5 s\]. If the fit is not valid, calibrate once more. If it fails
again, set profile_ok = 0 and use the class table for that vehicle (the
CLS method), so the system never stops.

4\) Estimated speed. Compare it with the hidden true speed to measure
how good the calibration is (this is an evaluation only).

  -------- -----------------------------------------------------------------
  **E9**   ŝ_v = t_ref / a_v

  -------- -----------------------------------------------------------------

  --------- -----------------------------------------------------------------
  **E10**   err_v = ( ŝ_v − s_v ) / s_v

  --------- -----------------------------------------------------------------

5\) Update at recalibration. Blend the new slope into the old one. If
the new slope differs from the old one by more than 50 percent, set
profile_drift = 1 and keep the old profile until a second recalibration
confirms it. A sudden change means a hardware change, a throttled
processor, or an attacker playing slow.

  --------- -----------------------------------------------------------------
  **E11**   a_v ← ( 1 − γ_p ) · a_v + γ_p · a_new

  --------- -----------------------------------------------------------------

6\) Store the profile (a_v, r_v, σ̂\_v, time of calibration, flags) in a
table at the fog node, keyed by the long-term certificate id. Pseudonyms
are mapped to it by the CA, which the threat model trusts.

**OUTPUT**

-   profiles.csv: one row per vehicle and calibration time with a_v,
    r_v, σ̂\_v, ŝ_v, profile_ok, profile_drift.

-   The estimation error err_v of E10 for analysis (ground truth is used
    here only to evaluate).

**DONE WHEN**

-   With σ_L = 0.08, the median of \|err_v\| is small (a good result is
    within about 10 to 20 percent). If it is far larger, look at how R_i
    is handled.

-   Mean err_v is close to zero for each class, so there is no
    systematic bias.

-   Fewer than 2 percent of vehicles end with profile_ok = 0.

-   Sybil vehicles are calibrated like others: their profiles are not
    shifted, because calibration was done alone.

**COMMON MISTAKES**

-   Calibrating each pseudonym separately, or while the vehicle answers
    other puzzles. A Sybil attacker would calibrate as slow and then
    match its own slow times.

-   Using only one puzzle size. Then the network delay and the compute
    time cannot be separated. Use at least two sizes.

## Step 6. Compute the VDF score with four methods (C1)

+-----------------------------------------------------------------------+
| **Contribution 1**                                                    |
|                                                                       |
| This step makes C1 testable: the new method is compared with three    |
| others on exactly the same puzzle events.                             |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| For every puzzle answer we ask "was this slower or faster than        |
| normal?". There are four ways to define "normal": one fixed value for |
| everybody (the base paper), the average of the declared device class, |
| the vehicle's own profile (ours), and the true speed (the perfect but |
| impossible reference).                                                |
+-----------------------------------------------------------------------+

**PURPOSE**

Turn each (T, Ta) pair into a score between 0 and 1 under each method,
and into a slowdown ratio that the neural network can use.

**INPUT**

-   vdf_events.csv (Step 4), profiles.csv (Step 5), device_classes.csv
    (Step 2), hidden true speeds (for ORC only).

-   Parameters: δ_0 = 0.05, z_tol = 2, ε = 1e-6, σ_fleet.

**PROCESSING**

1\) Expected time under each method. FIX is the base paper (one line for
all, made for the reference device). CLS uses the class written in the
certificate, which an attacker can lie about. CAL is the proposed method
and uses the vehicle's own profile. ORC uses the true speed, so it is an
upper bound and cannot be built in practice. The offset r_ref is the
median round-trip delay measured in a clean run.

+-----+----------------------------------------------------------------+
| *   | FIX: Te_i = a_ref · T_i + r_ref (a_ref = t_ref)                |
| *E1 |                                                                |
| 2** | CLS: Te_i = ( t_ref / s_cls(v) ) · T_i + r_ref                 |
|     |                                                                |
|     | CAL: Te_i = a_v · T_i + r_v (proposed)                         |
|     |                                                                |
|     | ORC: Te_i = ( t_ref / s_v ) · T_i + r_ref                      |
+-----+----------------------------------------------------------------+

2\) Relative deviation: how far the observed time is from the expected
one, as a share of the expected one.

  --------- -----------------------------------------------------------------
  **E13**   D_i = \| Ta_i − Te_i \| / ( Te_i + ε )

  --------- -----------------------------------------------------------------

3\) Tolerance. Even an honest device has some noise, so a small
deviation must be allowed. The tolerance is at least δ_0 = 5 percent
(the base paper's value). For CAL it also grows with the noise that this
device showed in its own calibration (z_tol = 2 noise units). For the
other methods the noise is a single fleet value σ_fleet, measured as the
standard deviation of D over honest events in a clean run with Mix-0.
This makes the comparison fair: every method is allowed a noise margin.

+-----+----------------------------------------------------------------+
| *   | δ_i = max( δ_0, z_tol · σrel_i )                               |
| *E1 |                                                                |
| 4** | σrel_i = σ̂\_v / ( Te_i + ε ) for CAL σrel_i = σ_fleet for FIX, |
|     | CLS, ORC                                                       |
+-----+----------------------------------------------------------------+

4\) The VDF score. It is zero inside the tolerance and grows linearly
outside it. This is the form of the base paper's Algorithm 2.

  --------- -----------------------------------------------------------------
  **E15**   VDF_score_i = clip( D_i − δ_i, 0, 1 )

  --------- -----------------------------------------------------------------

5\) The slowdown ratio q_i is a second, unclipped view of the same
event. It is a new input of the CNN-LSTM, because it tells the network
how much slower than expected the answer was.

  --------- -----------------------------------------------------------------
  **E16**   q_i = Ta_i / ( Te_i + ε )

  --------- -----------------------------------------------------------------

6\) When can the VDF layer see a Sybil attacker at all? The measured
ratio is about κ × u, so the deviation is about κ − 1 when κ \> 1. It is
visible only if that is larger than the tolerance. This means a Sybil
attacker with at least as many cores as identities (k ≤ c) is invisible
here. Say so in the paper, and let the other layers carry that case.

  --------- -----------------------------------------------------------------
  **E17**   A Sybil attacker is visible to the VDF layer only if κ − 1 \> δ,
            that is k_conc \> c_v · ( 1 + δ )

  --------- -----------------------------------------------------------------

7\) Compute all four scores for every event and store them in separate
columns (vdf_score_FIX, vdf_score_CLS, vdf_score_CAL, vdf_score_ORC, and
the same for Te, D, q). A config switch vdf_method chooses which one
feeds the pipeline in Step 7. The default is CAL.

8\) Per identity and beacon time t, the pipeline uses the most recent
puzzle result of that identity (at most 10 s old). If an identity has no
result yet, its VDF score is 0 and its q is 1, and the flag vdf_missing
= 1 is set.

**OUTPUT**

-   The columns above, joined to the identity-time table in Step 10.

-   σ_fleet and r_ref values saved in calibration_constants.json.

**DONE WHEN**

-   With Mix-0 (all class H) the four methods give almost the same
    scores, so the new method does no harm when the fleet is uniform.

-   With Mix-2, FIX gives high scores to honest class M and L vehicles.
    CAL and ORC give scores close to zero for them.

-   For Sybil vehicles with κ ≥ 1.5, CAL and ORC give large scores.

-   All scores are between 0 and 1 and none is NaN.

**COMMON MISTAKES**

-   Giving different tolerances to different methods. Then the
    comparison is not fair.

-   Using the true speed in any method except ORC. That would leak
    ground truth.

-   Using one-sided deviation. Very fast answers also deserve attention
    (precomputation), so keep the absolute value.

## Step 7. Compute the other Layer-1 scores and the suspicion score

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Three more checks are added to the VDF score. Is the claimed speed    |
| consistent with how far the car actually moved? Are the beacons sent  |
| at regular intervals? Has this identity been suspicious before? The   |
| four scores are fused into one suspicion score and compared with a    |
| moving threshold.                                                     |
+-----------------------------------------------------------------------+

**PURPOSE**

Reproduce the base paper's Layer 1 exactly and give it the new VDF
score. This step is unchanged from the base paper except for the source
of the VDF score.

**INPUT**

-   Beacons (claimed position, speed, timestamp) in a window of W = 7
    beacons.

-   The VDF score of Step 6 under the active method.

-   Parameters: λ = 0.3, k_c = 1.5, buffer size B = 200, CV floor 0.05.

**PROCESSING**

1\) Spatial score. D_obs is the distance between the last two claimed
positions, V_avg is the mean claimed speed of the last two beacons, and
Δt is the time between them. If the car says it drives fast but has
hardly moved, or the opposite, the score is high.

  --------- -----------------------------------------------------------------
  **E18**   Spatial_i = clip( \| D_obs − V_avg · Δt \| / ( V_avg · Δt + ε ),
            0, 1 )

  --------- -----------------------------------------------------------------

2\) Temporal score. The coefficient of variation CV measures how
irregular the intervals between the last W beacons are. CV_max is set so
that the score reflects current conditions: take the 95th percentile of
CV over all identities seen by the fog node in the last 100 s, and never
less than the floor 0.05.

+-----+----------------------------------------------------------------+
| *   | CV_i = std( Δb_1 ... Δb_W ) / mean( Δb_1 ... Δb_W )            |
| *E1 |                                                                |
| 9** | Temporal_i = clip( CV_i / CV_max, 0, 1 )                       |
+-----+----------------------------------------------------------------+

3\) History score. h_i counts how many times this identity was flagged
before (flags from the pipeline, never from labels). It makes repeat
offenders stand out. Note the feedback effect: an early wrong flag
raises later scores. This is a known limit of the base design, and Step
14 (E6) does not change it.

  --------- -----------------------------------------------------------------
  **E20**   History_i = 1 − exp( −λ · h_i )

  --------- -----------------------------------------------------------------

4\) Dynamic weights. For each of the four categories g, compute a
threshold T_g from the median and the median absolute deviation (MAD) of
that category's scores over all identities in the current window, and
count the identities above it. The category that raises the most alarms
gets the largest weight (a Softmax of the counts).

+-----+----------------------------------------------------------------+
| *   | MAD(S) = median( \| S_i − median(S) \| )                       |
| *E2 |                                                                |
| 1** | T_g = clip( median(S_g) + k_g · MAD(S_g), 0.10, 0.95 ), k_g =  |
|     | 1.5                                                            |
|     |                                                                |
|     | C_g = number of identities with S_g,i \> T_g                   |
+-----+----------------------------------------------------------------+

  --------- -----------------------------------------------------------------
  **E22**   w_g = exp( C_g − C_max ) / Σ_h exp( C_h − C_max )

  --------- -----------------------------------------------------------------

5\) Suspicion score and threshold. Fuse the four scores with the
weights. Push each SS value into a circular buffer B_SS of 200 values
and compute the moving threshold from its median and MAD. An identity is
"likely Sybil" if SS_i \> T_ss. Those identities are sent on to the
CNN-LSTM (E34 adds the black-hole gate in Step 12).

  --------- -----------------------------------------------------------------
  **E23**   SS_i = Σ_g w_g · S_g,i, g ∈ { VDF, Spatial, Temporal, History }

  --------- -----------------------------------------------------------------

  --------- -----------------------------------------------------------------
  **E24**   T_ss = clip( median(B_SS) + 1.0 · MAD(B_SS), 0.20, 0.80 )

  --------- -----------------------------------------------------------------

**OUTPUT**

-   Columns spatial_score, temporal_score, history_score, vdf_score
    (active method), ss, t_ss, flag_ss.

**DONE WHEN**

-   All scores are in \[0, 1\], and none is NaN. The temporal score is 0
    until W intervals exist, and this is recorded in the column
    warmup_flag.

-   With the VDF method set to FIX and Mix-0, the output matches the
    regenerated base pipeline (Step 0) closely. This is the regression
    test for the whole of Part 2.

-   The threshold T_ss stays inside \[0.20, 0.80\].

**COMMON MISTAKES**

-   Computing the history count from the label. It must come from the
    pipeline's own flags.

-   Computing thresholds over the whole dataset at once. They must be
    computed in time order, from past values only.

## Step 8. Add black-hole behaviour and data traffic (C2)

+-----------------------------------------------------------------------+
| **Contribution 2**                                                    |
|                                                                       |
| Steps 8 and 9 build the black-hole integration.                       |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Cars now send data packets to each other over several hops. A         |
| black-hole car silently throws away some or all of the packets it     |
| receives. We record what each sender sees after handing a packet on.  |
+-----------------------------------------------------------------------+

**PURPOSE**

Create the packets and the dropping behaviour that the forwarding
monitor (Step 9) will observe, and the hop-by-hop logs that the routing
environment (Step 13) will use.

**INPUT**

-   attackers.csv (Step 3), the neighbour tables, the radio model.

-   Traffic parameters: one packet every Δ_pkt = 2 s per vehicle, 512
    bytes, destination at least 300 m away, destination changed every 30
    s, hop cap 15, observation timeout τ_fw = 0.3 s.

**PROCESSING**

1\) Traffic. Each vehicle creates a data packet every 2 s for a
destination vehicle chosen at random among those more than 300 m away,
so that every packet needs at least two hops.

2\) Forwarding rule in the data-collection runs (greedy geographic, as
in the base paper's baseline). A vehicle holding a packet picks, among
the neighbour identities it knows, the one that is closest to the
destination and closer than itself. It sends the packet and starts a
timer τ_fw. If no neighbour makes progress the packet is lost. Using the
baseline router here keeps the traffic pattern the same as in the base
paper. The DQN is trained later in the replay environment (Step 13).

3\) Why Sybil identities increase the harm. In greedy forwarding every
identity is a separate candidate. A vehicle with k identities at one
place appears as k candidates with almost the same position, so the
chance that one of them is the closest to the destination grows with k.
When this vehicle is also a black-hole (S3), more packets are sent into
the drop.

4\) Honest vehicles forward every packet they receive, unless the
channel loses it. Black-hole and gray-hole vehicles discard a packet
they received as next hop with probability p, and forward it otherwise.
They do not send an acknowledgement and do not retransmit the packet.

5\) Passive observation. The sender listens to the channel after handing
the packet on. If it hears the next hop retransmit the same packet
within τ_fw, the hop is recorded as forwarded = 1, otherwise 0. If the
next hop is the destination, the hop is recorded as is_dest = 1, because
the destination does not forward. These hops are not used by the
monitor.

6\) Log every hop in hops.csv: packet id, time, sender identity,
next-hop identity, link quality of the pair, forwarded, is_dest, per-hop
delay. In a separate ground-truth column, record whether the next hop
intentionally dropped the packet. This column is for checking only.

**OUTPUT**

-   hops.csv (observations) and the ground-truth drop flag in a separate
    file.

**DONE WHEN**

-   For an attacker with p = 1, every packet it received as next hop is
    dropped (check with the ground-truth flag).

-   For honest vehicles, the observed forwarding rate is below 1 and
    increases with link quality, because channel loss and missed
    overhearing also happen.

-   Every packet either reaches its destination, is dropped by a named
    vehicle, is lost by the channel, or reaches the hop cap. The four
    counts add up to the number of packets created.

**COMMON MISTAKES**

-   Dropping beacons or puzzle answers. The attack here is on data
    forwarding only.

-   Counting hops to the destination as "not forwarded". The destination
    keeps the packet by design.

## Step 9. Forwarding monitor and black-hole score (C2 core)

+-----------------------------------------------------------------------+
| **Contribution 2**                                                    |
|                                                                       |
| This is the main new idea of C2.                                      |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| For each identity we count how many packets were handed to it and how |
| many it passed on. A little loss is normal because radio links are    |
| imperfect, so we compare the observed passing rate with the rate we   |
| would expect from the link quality. The shortfall is the estimate of  |
| how much the car drops on purpose.                                    |
+-----------------------------------------------------------------------+

**PURPOSE**

Turn the hop logs into per-identity evidence of dropping, corrected for
channel loss, that can be used as features, as a gate for the CNN-LSTM,
and in the routing state.

**INPUT**

-   hops.csv (Step 8): forwarded, is_dest, link quality LQ, per-hop
    delay.

-   Parameters: W_f = 10 s, α = β = 1, n_0 = 5, ε = 1e-6, the floor 0.05
    in E27.

-   The fog node receives the observations from all senders with a delay
    of at most 1 s.

**PROCESSING**

1\) Counts. At every beacon time t, for every identity j, count over the
last W_f = 10 s all packets that were handed to j as next hop (excluding
hops to the destination), and those that the sender saw j forward. The
fog node adds up the reports of all senders.

+-----+----------------------------------------------------------------+
| *   | n_j = number of data packets sent to identity j as next hop in |
| *E2 | ( t − W_f, t \] (j is not the destination)                     |
| 5** |                                                                |
|     | f_j = number of those packets that the sender saw j forward    |
|     | within τ_fw                                                    |
+-----+----------------------------------------------------------------+

2\) Forwarding ratio. The constants α = β = 1 add one imaginary success
and one imaginary failure, so that identities with few observations do
not get extreme values. With no observations the ratio is 0.5, which
means "unknown".

  --------- -----------------------------------------------------------------
  **E26**   FR_j = ( f_j + α ) / ( n_j + α + β )

  --------- -----------------------------------------------------------------

3\) Expected ratio. LQ_j is the link quality to j (the share of j's last
10 beacons that the sender received), averaged over the senders that
observed j. A forwarded packet has to cross the link twice in effect
(the packet to j, then the overheard retransmission), so for an honest
node we expect about LQ². The floor 0.05 avoids division by a tiny
number.

  --------- -----------------------------------------------------------------
  **E27**   FRexp_j = max( 0.05, LQ_j² )

  --------- -----------------------------------------------------------------

4\) Estimated drop probability. If the observed ratio is much lower than
expected, the shortfall is what the car dropped. For an honest node this
is close to 0. For a node with drop probability p it is close to p.

  --------- -----------------------------------------------------------------
  **E28**   p̂\_j = clip( 1 − FR_j / FRexp_j, 0, 1 )

  --------- -----------------------------------------------------------------

5\) Confidence and black-hole score. With few observations the estimate
is unreliable. The confidence weight w_j grows with the number of
observations n_j (n_0 = 5 means about 63 percent confidence at five
observations). The black-hole score is the estimate scaled by the
confidence.

  --------- -----------------------------------------------------------------
  **E29**   w_j = 1 − exp( − n_j / n_0 )

  --------- -----------------------------------------------------------------

  --------- -----------------------------------------------------------------
  **E30**   BH_score_j = w_j · p̂\_j

  --------- -----------------------------------------------------------------

6\) Two more features. The burst ratio compares the longest run of
consecutive unforwarded packets, Lmax_j, with n_j. It separates a
black-hole (one long run) from random channel loss. The delay deviation
DD_j compares the mean relay delay d̄\_j of j with the median relay delay
d̃ of all identities in the same RSU area.

  --------- -----------------------------------------------------------------
  **E31**   BR_j = Lmax_j / ( n_j + ε )

  --------- -----------------------------------------------------------------

  --------- -----------------------------------------------------------------
  **E32**   DD_j = clip( \| d̄\_j − d̃ \| / ( d̃ + ε ), 0, 1 )

  --------- -----------------------------------------------------------------

7\) Threshold. As for the suspicion score, keep a circular buffer B_BH
of the last 200 BH scores and compute the moving threshold from its
median and MAD. An identity is flagged when BH_score_j \> T_bh.

  --------- -----------------------------------------------------------------
  **E33**   T_bh = clip( median(B_BH) + 1.0 · MAD(B_BH), 0.20, 0.80 )

  --------- -----------------------------------------------------------------

8\) Calibrate the expected ratio on honest data. Run five seeds without
attackers, plot the observed ratio against LQ, and compare it with LQ².
If the mean absolute difference is more than 0.1, replace E27 by a
fitted curve (for example an isotonic regression of observed ratio on LQ
from these runs) and use that curve everywhere. Save the choice in
calibration_constants.json.

9\) Write the new feature columns: fw_n_obs (n_j), fw_FR (FR_j), fw_phat
(p̂\_j), fw_BR (BR_j), fw_DD (DD_j), and the derived bh_score, t_bh,
flag_bh. The first five are inputs of the CNN-LSTM (together with vdf_q
from Step 6 they make the six new inputs). bh_score is not a model
input, because it is a function of the others. It is used for gating and
for routing.

**OUTPUT**

-   Columns fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD, bh_score, t_bh,
    flag_bh for every identity and beacon time.

-   The honest-run calibration plot and the decision about the
    expected-ratio curve.

**DONE WHEN**

-   On honest-only runs the median BH score is near 0 and the share of
    identities above T_bh is small.

-   For black-hole vehicles with p = 1, BH_score rises with n_j and
    exceeds T_bh after enough observations. For p = 0.3 it rises more
    slowly.

-   Many identities have small n_j (the confidence weight handles this).
    Plot the histogram of n_j to confirm.

-   No column uses any ground-truth information.

**COMMON MISTAKES**

-   Ignoring channel loss. Without the LQ correction, honest nodes at
    the edge of the range look like black-holes.

-   Counting hops to the destination as drops.

-   Letting an observer's report be used before it could have arrived.
    Respect the 1 s delay.

## Step 10. Log the dataset

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Put everything into one table with one row per identity per beacon.   |
| Every column must have a name, a meaning, a formula or source, and a  |
| role (input, label, evaluation only, or ground truth).                |
+-----------------------------------------------------------------------+

**PURPOSE**

Create the single dataset that the models use. Every column and every
row must be explainable at a review or exhibition, and every row must
come from the simulation.

**INPUT**

-   Raw logs of Step 1, the scores of Steps 6, 7 and 9, the ground truth
    of Step 3.

**PROCESSING**

1\) One row for each (run, identity, beacon time t), for t after the 60
s warm-up. The number of rows of a run is (number of identities) × 540
with the defaults. The number of identities is about N × (1 + 1.75 ρ) in
mixed runs, because attackers have 2.75 identities on average (shares
0.25, 0.25, 0.50 with k average 3.33, 1, 3.33). Example: N = 150 and ρ =
0.20 give about 200 identities and about 109,000 rows per run.

2\) Write one file per run, named by the run id of Step 16, in a
columnar format (Parquet) with a CSV copy for the exhibition. Write a
manifest with the number of rows, the SHA-256 checksum, and the config
used.

3\) Fill the columns of the table below. Do not rename the existing 13
raw and 10 Layer-1 columns of the base dataset. They keep their meaning.

4\) Write the dictionary as data_dictionary.csv with the columns: name,
group, meaning, source or formula, role, unit, range. Generate it from
the code, not by hand.

**OUTPUT**

-   One data file per run, manifest.csv, and data_dictionary.csv.

**DONE WHEN**

-   No NaN in any model input column (warm-up rows are removed, or
    marked and excluded).

-   Every column in the file is in the dictionary and vice versa.

-   Each row can be traced to a simulation log line (spot-check 20
    random rows by hand).

-   The role of each ground-truth column is "ground truth", and no such
    column is in the model-input list of Step 11.

### The columns

  ----------------------------------------------------------------------------
  **Group**            **Columns**                         **Role**
  -------------------- ----------------------------------- -------------------
  **Identification**   run_id, seed, N, rho, mix_id, t,    Meta (used to group
                       phys_id, identity_id                and split, never as
                                                           input)

  **Ground truth**     scenario (S0 to S3), k_v, p_drop,   Ground truth
                       device_class_true,                  (labels and
                       true_speed_factor                   evaluation only)

  **Labels**           y_sybil, y_bh, y_mal                Targets

  **Base raw features  The 13 mobility and radio columns   Model input
  (13)**               of the base dataset, including      
                       dist_to_rsu (now in the SUMO frame) 

  **Base Layer-1       The 10 derived columns of the base  Model input
  columns (10)**       dataset, with vdf_score now from    
                       the active method, including        
                       spatial_score, temporal_score,      
                       history_score, ss                   

  **New inputs (6)**   vdf_q, fw_n_obs, fw_FR, fw_phat,    Model input (C1:
                       fw_BR, fw_DD                        vdf_q; C2: the
                                                           other five)

  **C1 analysis**      vdf_Te_FIX, vdf_Te_CLS, vdf_Te_CAL, Evaluation only
                       vdf_Te_ORC, vdf_score_FIX,          (the active score
                       vdf_score_CLS, vdf_score_CAL,       is already in the
                       vdf_score_ORC, a_v, r_v, sigma_v,   Layer-1 columns)
                       s_hat, profile_ok, profile_drift,   
                       vdf_missing                         

  **C2 analysis**      bh_score, t_bh, flag_bh, t_ss,      Gating and routing,
                       flag_ss                             not a model input

  **Filled later (Step P_S, P_B, P_mal, trust, blacklisted Predictions
  12)**                                                    
  ----------------------------------------------------------------------------

The model input has F = 13 + 10 + 6 = 29 columns. This number is used in
Step 12, so do not change it without updating that step.

## Step 11. Split, clean and build windows

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Make sure that the test cars and environments are completely new to   |
| the model. Then cut each identity's history into overlapping windows  |
| of seven beacons.                                                     |
+-----------------------------------------------------------------------+

**PURPOSE**

Remove leakage (defect X4) and prepare the arrays for the CNN-LSTM.

**INPUT**

-   The run files of Step 10 for the 10 seeds of the core campaign,
    window length W = 7.

**PROCESSING**

1\) Split by environment. Seeds 1 to 7 go to training and validation.
Seeds 8 to 10 are the test set and are not touched until the final
evaluation. Every split contains all densities N.

2\) Within seeds 1 to 7, group by (seed, phys_id) and hold out 15
percent of the groups for validation, chosen so that each scenario S0 to
S3 is represented. All identities of one physical vehicle (all
pseudonyms of an attacker) are in the same group, so no attacker appears
on both sides of the split.

3\) Windows. For each identity, form sliding windows of W = 7
consecutive beacon rows with a stride of 1. A window never crosses
identities or runs. The input is a 7 × 29 matrix. The labels are those
of the last row (labels are constant per identity anyway): the pair
(y_sybil, y_bh).

4\) Scaling. Standardise the 13 raw features (z-score) with the mean and
standard deviation of the training windows only. The score columns are
already in \[0, 1\] and are kept as they are. Save the scaler.

5\) Class imbalance. Do not rebalance the training data. Use the class
weights of E35 instead. For the comparison with the conference paper
only, build an extra balanced version of the test set (50 percent
genuine, 50 percent Sybil by undersampling genuine) and mark it clearly.
The main results use the natural ratio.

6\) Leakage checklist. Check each line and write the result to
leakage_report.md.

-   No ground-truth, label or meta column is in the 29 inputs.

-   The history score and the thresholds were computed from past
    pipeline flags only.

-   No window crosses a group, run or split boundary.

-   The scaler, the class weights and the thresholds τ_S and τ_B were
    fitted on training or validation data only.

-   The test set was used once.

**OUTPUT**

-   train.npz, val.npz, test.npz (arrays of shape n × 7 × 29 with
    labels), scaler.pkl, split_manifest.csv, leakage_report.md.

**DONE WHEN**

-   The overlap of (seed, phys_id) groups between train, validation and
    test is exactly zero.

-   The array shapes are n × 7 × 29, and each scenario S0 to S3 appears
    in all three splits.

-   The leakage checklist is fully ticked.

**COMMON MISTAKES**

-   Splitting by row, by window or by identity. This is the leak of
    defect X4.

-   Computing the scaler on all data "because it is easier".

## Step 12. Train the detector, set the thresholds, update trust and blacklist

+-----------------------------------------------------------------------+
| **Contribution 2 (and the input q of C1)**                            |
|                                                                       |
| The base CNN-LSTM is extended: 29 inputs and two outputs.             |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| A neural network looks at the last seven beacons of a suspicious      |
| identity and gives two probabilities: "is it a Sybil identity?" and   |
| "is it a black-hole?". Two thresholds, set on validation data, turn   |
| them into decisions. The decisions update a trust score and a         |
| blacklist.                                                            |
+-----------------------------------------------------------------------+

**PURPOSE**

Combine all evidence into final decisions and feed the router with trust
and blacklist information.

**INPUT**

-   The arrays of Step 11 and the scores of Steps 7 and 9.

-   Parameters: W = 7, F = 29, β = 1.5, class-weight cap 10, learning
    rate 0.001, batch size 256, at most 100 epochs with early stopping
    (patience 10 on validation PR-AUC).

**PROCESSING**

1\) Gate. As in the base paper, only identities that Layer 1 finds
suspicious go to the neural network. The gate now has two parts, one for
each attack type. Identities that pass the gate are classified. The
others are called genuine.

  --------- -----------------------------------------------------------------
  **E34**   Send identity i to the CNN-LSTM if SS_i \> T_ss OR BH_score_i \>
            T_bh

  --------- -----------------------------------------------------------------

2\) Architecture (the base paper's, with the new widths). Input 7 × 29,
then Conv1D with 64 filters and kernel 3, then batch normalisation, max
pooling, dropout 0.3, LSTM with 64 units, dropout 0.3, Dense with 32
units and ReLU, and Dense with 2 units and sigmoid. The two outputs are
P_S (Sybil) and P_B (black-hole). Parameter count: Conv1D 29 × 3 × 64 +
64 = 5,632; batch normalisation 128; LSTM 4 × (64 × 64 + 64 × 64 + 64) =
33,024; Dense(32) 2,080; Dense(2) 66. The total is 40,930 trainable
parameters (about 160 KB in float32). With the base inputs and one
output it would be 39,745, which agrees with the conference paper.

3\) Training. Train on all windows of the training split (decision D7:
more data and no selection effect), then evaluate in two ways:
standalone (all test windows) and in the pipeline (only gated windows,
others genuine). The loss is the sum of two binary cross-entropies with
class weights.

+-----+----------------------------------------------------------------+
| *   | Loss = BCE_S + BCE_B                                           |
| *E3 |                                                                |
| 5** | BCE_u = − \[ ω_u · y_u · log P_u + ( 1 − y_u ) · log( 1 − P_u  |
|     | ) \], u ∈ { S, B }                                             |
|     |                                                                |
|     | ω_u = min( 10, N_neg,u / N_pos,u )                             |
+-----+----------------------------------------------------------------+

4\) Thresholds. Choose τ_S for P_S and τ_B for P_B separately, as the
value that maximises F-beta on the validation set. β = 1.5 weighs recall
more than precision, because missing an attacker is worse than a false
alarm (the base paper used the same idea and obtained about 0.38).

+-----+----------------------------------------------------------------+
| *   | Fβ = ( 1 + β² ) · Prec · Rec / ( β² · Prec + Rec ), β = 1.5    |
| *E3 |                                                                |
| 6** | τ_u = the threshold that maximises Fβ on the validation set, u |
|     | ∈ { S, B }                                                     |
+-----+----------------------------------------------------------------+

5\) Decision and blacklist. A gated identity is blacklisted if P_S ≥ τ_S
or P_B ≥ τ_B. The blacklist is kept at identity level (decision D8) for
the rest of the run. For trust, combine the two probabilities as the
chance that the identity is bad in at least one way. Identities that did
not pass the gate have P_mal = 0.

  --------- -----------------------------------------------------------------
  **E37**   P_mal = 1 − ( 1 − P_S ) · ( 1 − P_B )

  --------- -----------------------------------------------------------------

6\) Trust. Trust starts at 1 and moves toward 1 − P_mal with weights 0.7
(past) and 0.3 (new). It is used in the routing state and in the
security risk of the reward.

  --------- -----------------------------------------------------------------
  **E38**   Trust_i(t+1) = 0.7 · Trust_i(t) + 0.3 · ( 1 − P_mal,i(t) ),
            Trust_i(0) = 1

  --------- -----------------------------------------------------------------

7\) Write the predictions to the data (P_S, P_B, P_mal, trust,
blacklisted) and save the model, thresholds.json, and the training
curves.

**OUTPUT**

-   Model file, thresholds.json (τ_S, τ_B), the prediction columns,
    training curves, a table of the parameter count.

**DONE WHEN**

-   The model summary reports 40,930 trainable parameters.

-   Validation PR-AUC improves and then flattens. Training and
    validation losses do not diverge strongly.

-   On the test set, the standalone result and the pipeline result are
    both reported, per output (P_S, P_B) and for y_mal.

-   Genuine identities of device classes M and L are not blacklisted
    more often than class H after C1 (look at FPR by class, E43).

**COMMON MISTAKES**

-   Tuning thresholds on the test set.

-   Using the true labels to decide gating or blacklisting in the
    pipeline run.

## Step 13. Routing environment and the DQN router

+-----------------------------------------------------------------------+
| **Contribution 2**                                                    |
|                                                                       |
| The router now sees forwarding evidence and is punished for sending   |
| packets into a drop.                                                  |
+-----------------------------------------------------------------------+

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| The router is a small neural network that gives each possible next    |
| hop a score. During training it practises on thousands of journeys in |
| a replay of the logged traffic, and it learns to avoid nodes that     |
| look dangerous.                                                       |
+-----------------------------------------------------------------------+

**PURPOSE**

Train and test routers that keep the delivery ratio high even when some
vehicles drop packets.

**INPUT**

-   The logged snapshots of the test and training seeds: positions,
    claimed state, link qualities, per-hop delays, trust, blacklist, BH
    scores.

-   Parameters: radio range 300 m, hop cap 15, γ = 0.95, ε from 0.10 to
    0.01, replay buffer 20,000, batch 64, target update every 200 steps,
    3,000 training episodes, 500 test journeys per configuration,
    terminal rewards ±1.0.

**PROCESSING**

1\) Build the replay environment. For a time t of a run, the graph has
an identity as a node, and an edge between two identities if their true
physical distance is at most 300 m. The router sees the claimed state of
the candidates (claimed position and speed, trust, blacklist flag, BH
score, forwarding ratio). The outcome of a hop follows the true
behaviour. The topology is held fixed during a journey (decision D9),
because a journey of at most 15 hops lasts far less than a second.

2\) A journey. Draw a source and a destination whose true distance is
more than 300 m. At each hop, the candidate set is all non-blacklisted
neighbours of the current node that are closer to the destination than
the current node. If it is empty, allow non-blacklisted neighbours
without progress. If it is still empty, the journey fails.

3\) State. For every candidate n the router sees 11 values, all scaled
to \[0, 1\]: distance from the current node to n (divided by 300 m),
distance from n to the destination (divided by the area diagonal),
delivery ratio PDR_n of n over the last 60 s, link quality LQ_n,
normalised delay, normalised density around n (divided by N_max),
claimed speed (divided by 13.9 m/s), blacklist flag BL_n, trust, and the
two new values: the forwarding ratio FR_n and the black-hole score
BH_score_n.

4\) Outcome of a hop. The packet reaches n with probability equal to the
true link quality. If n is a black-hole or gray-hole vehicle it then
drops the packet with its probability p. Otherwise n forwards it. A hop
to the destination ends the journey as delivered.

5\) Security risk and reward. The risk of a candidate is the largest of
three warnings. The reward per hop is the base paper's formula with the
new risk. The end-of-journey reward teaches the router that a dropped
packet is a failure (this part is new and is used for all learned
routers, so the comparison stays fair).

  --------- -----------------------------------------------------------------
  **E39**   sec_risk_n = max( BL_n, 1 − Trust_n, BH_score_n )

  --------- -----------------------------------------------------------------

+-----+----------------------------------------------------------------+
| *   | r_hop = 0.40 · PDR_n − 0.25 · delay_norm_n − 0.15 − 0.20 ·     |
| *E4 | sec_risk_n                                                     |
| 0** |                                                                |
|     | r_end = +1.0 if the packet is delivered, −1.0 if it is         |
|     | dropped, lost, or reaches the hop cap                          |
+-----+----------------------------------------------------------------+

6\) The network and the learning rule. The Q-network scores one
candidate: 11 inputs, two hidden layers of 64 units with ReLU, one
output (4,993 parameters: 768 + 4,160 + 65). The router picks the
candidate with the largest score. During training it picks randomly with
probability ε, and ε falls from 0.10 to 0.01 (multiply by 0.999 after
each episode, not below 0.01). The target uses a copy of the network
that is updated every 200 steps. Use the Adam optimiser with learning
rate 0.001 and the Huber loss.

  --------- -----------------------------------------------------------------
  **E41**   y_target = r + γ · max over n′ of Q_target( s′\_n′ ) ( y_target =
            r at the end of a journey )

  --------- -----------------------------------------------------------------

7\) Routers to compare. **R1** greedy geographic (the base paper's
baseline). **R2** trust-greedy: among progress candidates that are not
blacklisted, take the one with the highest trust. **R3** the base DQN
(nine-value state, base reward, trust from P_S only). **R4** the
proposed DQN (eleven-value state, new risk and terminal reward, trust
from P_mal). Train R3 and R4 in the same environment with the same seeds
and settings.

8\) Train on the training seeds only. Evaluate on 500 journeys per
configuration drawn from the test seeds. Log every journey: route,
outcome, hops, delay, whether it passed through a black-hole vehicle or
a blacklisted identity.

**OUTPUT**

-   Trained R3 and R4 models, learning curves, and journeys.csv with one
    row per test journey and router.

**DONE WHEN**

-   In a run without attackers, all routers deliver almost all packets.
    This confirms the environment.

-   With black-hole attackers, R1's delivery falls as ρ × p increases.
    This confirms the attack has an effect.

-   The learning curve of R4 rises and flattens before 3,000 episodes.

-   The journey log contains the fields needed for PDR, delay, hops, BAR
    and DER (E44).

**COMMON MISTAKES**

-   Letting the router see true positions or labels. It sees only
    claimed state and pipeline outputs.

-   Training and testing on the same seeds.

-   Using different training budgets for R3 and R4.

## Step 14. Experiments

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Six experiments answer the questions in Part 1.3. All of them use the |
| same logs, models and metrics, and every number is reported as a mean |
| over seeds with a spread.                                             |
+-----------------------------------------------------------------------+

**PURPOSE**

Produce the evidence for C1 and C2 and for their combination, with
enough repeats and tests to be convincing, and report the cases where a
component does not help.

**INPUT**

-   All models and thresholds from Steps 6 to 13, the metric definitions
    below, and the run plan table.

**METRICS**

Detection is measured with the usual counts for each output and for the
overall label:

+-----+----------------------------------------------------------------+
| *   | FPR = FP / ( FP + TN ) FNR = FN / ( FN + TP )                  |
| *E4 |                                                                |
| 2** | Prec = TP / ( TP + FP ) Rec = TP / ( TP + FN ) F1 = 2 · Prec · |
|     | Rec / ( Prec + Rec )                                           |
+-----+----------------------------------------------------------------+

For C1, the false positive rate is also computed for genuine identities
of each true device class, and the gap between the worst and the best
class is the fairness gap:

+-----+----------------------------------------------------------------+
| *   | FPR_cls = FP_cls / ( FP_cls + TN_cls ) (genuine identities     |
| *E4 | whose true device class is cls)                                |
| 3** |                                                                |
|     | Gap = max over cls of FPR_cls − min over cls of FPR_cls        |
+-----+----------------------------------------------------------------+

Also report ROC-AUC and PR-AUC (area under the precision-recall curve,
better for rare attackers), and the true positive rate at a fixed 5
percent false positive rate. For routing:

+-----+----------------------------------------------------------------+
| *   | PDR = ( 1 / M ) · Σ_m d_m                                      |
| *E4 |                                                                |
| 4** | BAR = 1 − ( hops through blacklisted identities ) / ( all hops |
|     | )                                                              |
|     |                                                                |
|     | DER = ( journeys with at least one hop through a black-hole    |
|     | vehicle ) / M                                                  |
+-----+----------------------------------------------------------------+

PDR is the packet delivery ratio (d_m is 1 if journey m is delivered
within the hop cap, else 0). BAR is the blacklist avoidance rate. DER is
the drop exposure rate. Also report the mean end-to-end delay and the
mean hop count of delivered journeys, and for detection the time from
the first dropped packet of an attacker to its blacklisting (detection
delay).

**PROCESSING**

### E1. Hardware normalisation (C1)

-   **Question.** Does normalising by device cut false positives on slow
    genuine devices without losing Sybil detection?

-   **Setting.** N = 150, Sybil-only attackers (S1), ρ = 0.20, fleets
    Mix-0, Mix-1, Mix-2, 10 seeds.

-   **Compared.** The four VDF methods FIX, CLS, CAL, ORC, first the VDF
    score alone, then the whole pipeline.

-   **Report.** Overall FPR, FPR by device class, fairness gap, ROC-AUC
    of the VDF score, TPR at 5 percent FPR, and the pipeline F1.

-   **What to expect (a hypothesis to test, not a promise).** With Mix-0
    the methods are equal. With Mix-2 FIX has a high FPR for classes M
    and L and a large gap. CAL is close to ORC.

### E2. Black-hole detection (C2)

-   **Question.** Can forwarding evidence detect black-hole and
    gray-hole vehicles, and the Sybil-assisted ones?

-   **Setting.** N = 150, Mix-1, scenarios S2 and S3 in separate runs, ρ
    ∈ {0.05, 0.10, 0.20, 0.30}, p ∈ {0.3, 0.5, 0.7, 1.0}, 5 seeds.

-   **Compared.** D1 a fixed threshold on the BH score (0.5), D2 Layer 1
    only (suspicion score), D3 the CNN-LSTM with the 23 base inputs and
    two outputs (it cannot see forwarding), D4 the proposed detector.

-   **Report.** Precision, recall, F1, FPR, PR-AUC and the detection
    delay, by p and by ρ. Show the weakest case (p = 0.3) honestly.

### E3. Routing under attack (C2)

-   **Question.** Does the black-hole-aware router keep delivery high?

-   **Setting.** Grid: S3 and S2, ρ ∈ {0.10, 0.20, 0.30}, p ∈ {0.5,
    1.0}, N = 150. Density sweep: N ∈ {50, 100, 150, 200, 250, 300} at ρ
    = 0.20, S3, p ∈ {0.5, 1.0}, 3 seeds.

-   **Compared.** R1, R2, R3, R4.

-   **Report.** PDR, delay, hops, BAR and DER with intervals.

### E4. Ablation (both)

  ------------------------------------------------------------------------
  **System**     **VDF        **Forwarding inputs, P_B, BH  **Router**
                 method**     gate and reward**             
  -------------- ------------ ----------------------------- --------------
  **V0** (base)  FIX          No (23 inputs, one output)    R3

  **V1** (+ C1)  CAL          No                            R3

  **V2** (+ C2)  FIX          Yes (29 inputs, two outputs)  R4

  **V3** (C1 +   CAL          Yes                           R4
  C2)                                                       
  ------------------------------------------------------------------------

-   **Setting.** N = 150, Mix-1, ρ = 0.20, mixed attackers (S1, S2, S3),
    p drawn from the four values, 10 seeds.

-   **Also run (drop one at a time).** Without the burst ratio, without
    the delay deviation, without the confidence weight, without the
    black-hole gate, without P_B in the trust, without the terminal
    reward.

-   **Detection scoring.** V0 and V1 have no black-hole output. They are
    scored on y_sybil for detection, and on routing for the black-hole
    effect.

-   **Report.** Detection and routing metrics for V0 to V3. This is the
    answer to defect X6: report what the data say, including components
    that do not help.

### E5. Overhead

-   **Calibration cost.** Messages, bytes and total time per vehicle for
    m_cal = 6 puzzles, per calibration, and the share of channel use at
    N = 300.

-   **Inference.** CNN-LSTM latency per identity and per beacon on the
    CPU, and throughput at the largest number of identities of N = 300.

-   **Fog memory.** The size of the profile table and of the forwarding
    counters at N = 300.

### E6. Robustness of C1

-   **Noise.** σ_L ∈ {0.05, 0.08, 0.12, 0.20}. Report the calibration
    error and the FPR by class.

-   **Calibration length.** m_cal ∈ {2, 4, 6, 10}.

-   **Declared-class cheating (affects CLS only).** The share of
    attackers that declare class L in the certificate: 0, 50, 100
    percent. Re-score offline from the same logs.

-   **Sandbagging.** During calibration the attacker answers slower by a
    factor of 1.5 or 2, then solves normally later. Report how much the
    detection falls and how often profile_drift is raised. This shows a
    limit of C1. State it in the paper.

**RUN PLAN**

The simulation only produces logs, so each configuration is simulated
once and reused by all offline analyses (the four VDF methods and all
detectors read the same logs).

  --------------------------------------------------------------------------
  **Campaign**               **Design**                           **Runs**
  -------------------------- ------------------------------------ ----------
  A. Core (main dataset, E4, 6 densities × 10 seeds, Mix-1, ρ =   60
  E1 pipeline part)          0.20, mixed attackers                

  B. Hardware mixes (E1)     3 mixes × 10 seeds, N = 150, S1      30
                             only, ρ = 0.20                       

  C. Black-hole grid (E2,    4 values of ρ × 4 values of p × 2    160
  E3)                        scenarios × 5 seeds, N = 150         

  D. Density sweep (E3)      6 densities × 2 values of p × 3      36
                             seeds, S3, ρ = 0.20                  

  E. Noise (E6)              4 values of σ_L × 5 seeds, N = 150,  20
                             S1                                   

  F. Calibration length (E6) 4 values of m_cal × 5 seeds, N =     20
                             150, S1                              

  G. Sandbagging (E6)        2 factors × 5 seeds, N = 150, S1     10

  **Total**                                                       **336**
  --------------------------------------------------------------------------

Total time ≈ (number of runs × time of one run) ÷ (number of runs
executed in parallel). Time one run first, at N = 300 (the longest),
then decide whether to reduce the seeds. Do not cut the number of seeds
below 5 for any comparison that you test statistically.

**OUTPUT**

-   One result table per experiment (mean ± standard deviation over
    seeds, and the 95 percent interval) and the raw per-seed numbers in
    results/E\*/per_seed.csv.

**DONE WHEN**

-   Every table of Step 15 can be regenerated by one command from the
    stored logs and models.

-   In E1 with Mix-0 the methods agree (no harm). In E4 the four systems
    are all reported, whatever the result.

**COMMON MISTAKES**

-   Reporting a single seed or the best seed.

-   Choosing the "best" threshold on the test set.

-   Comparing a baseline that is trained on less data or less time than
    the proposed method.

## Step 15. Statistics, tables and figures for the paper

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Show not only that the new method is better on average, but that the  |
| difference is bigger than the random variation between simulations.   |
+-----------------------------------------------------------------------+

**PURPOSE**

Make the claims statistically sound and prepare every table and figure
that the journal needs (at least three figures and tables in total, each
cited in the text, with high resolution, no watermark, sentence-case
captions).

**INPUT**

-   The per-seed results of Step 14.

**PROCESSING**

1\) Report every metric as the mean over seeds, the standard deviation,
and the 95 percent confidence interval from the t-distribution (n =
number of seeds, s = the standard deviation across seeds).

  --------- -----------------------------------------------------------------
  **E45**   95% CI = x̄ ± t(0.975, n − 1) · s / √n

  --------- -----------------------------------------------------------------

2\) Significance. For each paired comparison (for example CAL against
FIX, for the same seeds and the same densities) use the Wilcoxon
signed-rank test on the per-seed values. With 10 seeds the smallest
possible two-sided p-value is about 0.002. For several comparisons at
once, correct with the Holm method. Also give an effect size, for
example the median difference. A tiny p-value with a tiny difference is
not a result.

3\) For AUC values, give a bootstrap interval (1,000 resamples of the
test identities, grouped by vehicle).

4\) Plan the paper artefacts. Number them in the order they are first
cited.

-   **Figure 1:** pipeline (Figure 1 of this guide, redrawn). **Figure
    2:** threat model (S1 to S3). **Figure 3:** why a fixed Te fails
    (Figure 2 of this guide, with real data). **Figure 4:** FPR by
    device class and method (E1). **Figure 5:** detection metrics
    against p and ρ (E2). **Figure 6:** PDR, delay and hops under attack
    (E3). **Figure 7:** overhead (E5).

-   **Table 1:** comparison with related work. **Table 2:** simulation
    parameters. **Table 3:** the 29 inputs. **Table 4:** E1 results.
    **Table 5:** E2 results. **Table 6:** E3 results. **Table 7:** E4
    ablation. **Table 8:** E6 robustness.

5\) Draw every figure from the stored results by script, with large
legible text, a legend for more than one series, and no title inside the
image. Keep the numbers in the tables and the text identical by
generating both from the same file.

**OUTPUT**

-   paper_artifacts/ with every table (CSV and editable form) and every
    figure (PNG at 300 dpi and a vector copy), generated by one script.

**DONE WHEN**

-   Every number quoted in the paper text can be found in a table or
    figure, and every table and figure is cited.

-   Re-running the script on the stored results gives identical tables.

## Step 16. Reproducibility, folder layout and timeline

+-----------------------------------------------------------------------+
| **In plain words**                                                    |
|                                                                       |
| Someone else, or you in six months, should be able to rebuild every   |
| number from the folder, the config file and one command.              |
+-----------------------------------------------------------------------+

**PURPOSE**

Keep the project organised, repeatable and shareable (the journal
encourages a data availability statement and open data).

**INPUT**

-   Everything produced in Steps 0 to 15.

**PROCESSING**

1\) Use this folder layout:

+-----------------------------------------------------------------------+
| vanet_c1c2/                                                           |
|                                                                       |
|   config.yaml all parameters of Appendix A                            |
|                                                                       |
|   versions.txt tool versions and machine                              |
|                                                                       |
|   sim/ SUMO networks, routes, OMNeT++ ini, RSU positions              |
|                                                                       |
|   logs/\<run_id\>/ raw logs of each run                               |
|                                                                       |
|   data/\<run_id\>.parquet dataset rows (Step 10) + manifest.csv       |
|                                                                       |
|   profiles/ calibration profiles (Step 5)                             |
|                                                                       |
|   models/ detector, scaler, thresholds, routers                       |
|                                                                       |
|   results/E1..E6/ per_seed.csv and summary tables                     |
|                                                                       |
|   paper_artifacts/ final tables and figures                           |
|                                                                       |
|   src/ python code, one module per step                               |
|                                                                       |
|   tests/ checks of the \"Done when\" lists                            |
|                                                                       |
|   docs/ this guide, data_dictionary.csv, defects.md                   |
+-----------------------------------------------------------------------+

1\) Name every run by its settings:
s{seed:02d}\_n{N:03d}\_r{rho_percent:02d}\_m{mix}\_a{scenario}\_p{p_percent:03d},
for example s03_n150_r20_m1_aS3_p100. The run id is the key in every
file.

2\) Write one test per "Done when" line in tests/ and run them all
before each campaign. A failed test stops the campaign.

3\) Record SHA-256 checksums of every data file in manifest.csv, and tag
the commit used for each campaign (campaign-A, and so on).

4\) Fix all random seeds (simulation seed, NumPy, the deep-learning
library, the Python hash seed) and store them in the config.

5\) Prepare the data and code release: remove nothing from the
dictionary, add a licence, and write the data availability statement for
the paper once the data are final.

**SUGGESTED TIMELINE**

These are rough durations for one person. Simulation runs and debugging
usually take longer than planned, so measure the time of one run before
you commit to the plan.

  ---------------------------------------------------------------------------
  **Week**   **Work**                                            **Steps**
  ---------- --------------------------------------------------- ------------
  1          Freeze the base, fix defects, build the grid, RSUs  0, 1, 2
             and radio, benchmark real devices.                  

  2          Vehicles, attackers, VDF solver model, calibration, 3, 4, 5, 6,
             four VDF methods, Layer 1.                          7

  3          Black-hole behaviour, traffic, forwarding monitor,  8, 9
             honest-run calibration. Pilot run on one density.   

  4          Campaigns A and B. Dataset, split, leakage report.  10, 11

  5          Detector, thresholds, trust. Campaign C and D.      12

  6          Routing environment and DQNs. E1 to E3.             13, 14

  7          E4 to E6 (campaigns E, F, G), statistics, figures   14, 15
             and tables.                                         

  8          Reproducibility pass, data release, paper drafting  16
             from Appendix E mapping.                            
  ---------------------------------------------------------------------------

**OUTPUT**

-   The folder above, a passing test suite, and a repeatable build of
    all results.

**DONE WHEN**

-   A fresh clone, the config file and the stored data produce the paper
    tables with one command and the tests pass.

# Appendix A. Symbols and parameters

One master list. Every step and equation uses these names and values.
The config file of Step 0 holds the parameters.

## A.1 Symbols

  -----------------------------------------------------------------------
  **Symbol**           **Meaning**
  -------------------- --------------------------------------------------
  N                    Number of vehicles in the network (density): 50,
                       100, 150, 200, 250, 300

  v                    A physical vehicle (one radio). A genuine one has
                       k_v = 1

  i, j                 An identity (pseudonym). i is used for VDF and
                       score equations, j for forwarding equations

  k_v                  Number of identities that vehicle v uses at the
                       same time (1 for genuine, 2, 3 or 5 for Sybil)

  k_conc,i             Number of puzzles that the vehicle of identity i
                       is solving at the moment of puzzle i (including i)

  ρ                    Attacker ratio: the share of physical vehicles
                       that are compromised

  p                    Drop probability of a black-hole or gray-hole
                       vehicle (0.3, 0.5, 0.7, 1.0)

  s_cls, s_v           Speed factor of a device class, and the hidden
                       true speed factor of vehicle v (H = 1.0 is the
                       reference)

  c_v                  Number of usable processor cores of vehicle v (H =
                       4, M = 2, L = 1)

  t_ref                Measured time of one modular squaring on the
                       reference device (class H)

  T, T_j, T_cal        VDF difficulty (number of sequential squarings);
                       the sizes in a calibration; the calibration set
                       {100, 200, 400}

  Ta_i, Te_i           Observed solve time (from send to receive) and
                       expected solve time of puzzle i

  C_i, R_i             Compute time and network round-trip delay inside
                       Ta_i

  u_i, κ_i, σ_L        Load factor (random, around 1), slowdown factor
                       from concurrency, and the spread of the load noise

  a_v, r_v, σ̂\_v       Calibration profile of vehicle v: time per
                       squaring (slope), network offset (intercept),
                       noise spread (residual)

  ŝ_v, err_v           Estimated speed factor and its relative error
                       against the true one

  D_i, δ_i, q_i        Relative deviation, tolerance and slowdown ratio
                       of puzzle i

  δ_0, z_tol, σ_fleet  Minimum tolerance (0.05), number of noise units
                       allowed (2), and the fleet noise level measured in
                       a clean run

  g, S_g, T_g, C_g,    Index of the four Layer-1 categories (VDF,
  w_g                  Spatial, Temporal, History), the scores,
                       thresholds, alarm counts and weights

  SS_i, T_ss, B_SS     Suspicion score of identity i, its moving
                       threshold, and the buffer of recent SS values

  W, W_f               Window of beacons for the CNN-LSTM (7), and the
                       forwarding window in seconds (10)

  n_j, f_j, FR_j,      Packets handed to identity j, packets seen
  FRexp_j, p̂\_j        forwarded, forwarding ratio, expected ratio,
                       estimated drop probability

  w_j, n_0, BH_score_j Confidence weight, its scale (5 observations), and
                       the black-hole score

  BR_j, DD_j           Burst ratio and relay delay deviation

  T_bh, B_BH           Moving threshold of the black-hole score and its
                       buffer

  P_S, P_B, P_mal      Detector outputs (Sybil, black-hole) and the
                       combined probability of being malicious

  τ_S, τ_B, β          Decision thresholds for the two outputs, and the
                       F-beta weight (1.5)

  y_sybil, y_bh, y_mal Ground-truth labels

  Trust_i, BL_n,       Trust score, blacklist flag, and security risk of
  sec_risk_n           candidate n

  M, d_m               Number of test journeys, and 1 if journey m is
                       delivered, else 0

  F                    Number of input features of the CNN-LSTM (29)
  -----------------------------------------------------------------------

## A.2 Parameters and defaults

  ---------------------------------------------------------------------------
  **Group**     **Parameter**              **Default**             **Used
                                                                   in**
  ------------- -------------------------- ----------------------- ----------
  Simulation    N values; run length;      50 to 300 step 50; 600  Step 1
                warm-up; beacon interval   s; 60 s; 1 s            

                Radio range; RSUs; fog     300 m; 3 RSUs with ids  Step 1
                link delay                 0, 1, 2; 2 ms           

                Seeds; train and           1 to 10; seeds 1 to 7;  Steps 0,
                validation; test           seeds 8 to 10           11

  Attackers     ρ (grid values)            0.20 (0.05, 0.10, 0.20, Step 3
                                           0.30)                   

                Scenario shares S1, S2, S3 0.25, 0.25, 0.50        Step 3
                in mixed runs                                      

                k; p                       {2, 3, 5}; {0.3, 0.5,   Step 3
                                           0.7, 1.0}               

                Sybil position offset;     30 m; 2 m/s; 0.2 s × (j Step 3
                speed noise; beacon delay  − 1)                    

  Devices       Classes H, M, L: s and c   1.0 and 4; 0.5 and 2;   Step 2
                                           0.25 and 1 (replace by  
                                           measured ratios)        

                Mixes H/M/L (percent)      Mix-0 100/0/0; Mix-1    Step 2
                                           30/40/30; Mix-2         
                                           20/30/50                

                σ_dev (unit variation);    0.10; 0.08; 2048        Steps 2, 4
                σ_L (load noise); modulus                          
                bits                                               

  VDF           T range; broadcast period; 500 to 3000; 10 s; 2 s  Step 4
                timeout                                            

                Difficulty weights         0.45, 0.35, 0.20; 300;  Step 4
                (density, threat, 1 −      13.9 m/s                
                speed); N_max; v_max                               

  Calibration   T_cal; m_cal;              {100, 200, 400} twice;  Step 5
                recalibration period       6; 300 s                

                EWMA weight γ_p; drift     0.3; 0.5; 0 to 0.5 s    Step 5
                limit; r_v range                                   

                δ_0; z_tol; ε              0.05; 2; 1e-6           Step 6

  Layer 1       W; λ; k_g; clip of T_g     7; 0.3; 1.5; \[0.10,    Step 7
                                           0.95\]                  

                Buffer B; clip of T_ss;    200; \[0.20, 0.80\];    Step 7
                CV_max rule                95th percentile over    
                                           100 s, floor 0.05       

  Black-hole    Packet interval; size;     2 s; 512 bytes; 30 s    Step 8
                destination change                                 

                τ_fw; hop cap; W_f         0.3 s; 15; 10 s         Steps 8, 9

                α, β; n_0; floor of FRexp; 1, 1; 5; 0.05; \[0.20,  Step 9
                clip of T_bh; buffer       0.80\]; 200             

  Detector      Inputs F; outputs          29 (13 + 10 + 6); 2     Step 12

                Layers                     Conv1D 64 k3, batch     Step 12
                                           norm, max pool, dropout 
                                           0.3, LSTM 64, dropout   
                                           0.3, Dense 32 ReLU,     
                                           Dense 2 sigmoid         

                Learning rate; batch;      0.001; 256; 100; 10;    Step 12
                epochs; patience; β;       1.5; 10                 
                weight cap                                         

                Trust weights              0.7 past, 0.3 new       Step 12

  Router        State size; hidden layers  11; 64, 64              Step 13

                γ; ε; replay; batch;       0.95; 0.10 to 0.01 (×   Step 13
                target update; episodes    0.999 per episode);     
                                           20,000; 64; 200 steps;  
                                           3,000                   

                Reward coefficients; end   0.40, 0.25, 0.15, 0.20; Step 13
                rewards                    +1.0 and −1.0           

                Test journeys per          500                     Steps 13,
                configuration                                      14

  Statistics    Seeds per comparison;      10 (5 or 3 in grids);   Step 15
                significance; correction   0.05; Holm              
  ---------------------------------------------------------------------------

# Appendix B. Index of equations

The first formula line of each equation is shown. The full form is in
the step.

  -------------------------------------------------------------------------------
  **No.**   **Name**           **Formula (first line)**               **Where**
  --------- ------------------ -------------------------------------- -----------
  E1        The VDF            y = x\^(2\^T) mod n_RSA                Step 4

  E2        The challenge      x = H( FID ‖ VID ‖ TS ‖ RN )           Step 4

  E3        Adaptive           factor = clip( 0.45·D_n + 0.35·L_n +   Step 4
            difficulty         0.20·(1 − S_n), 0, 1 )                 

  E4        Load factor        u_i = exp( Z_i ), Z_i \~ Normal( 0,    Step 4
                               σ_L² )                                 

  E5        Concurrency        κ_i = max( 1, k_conc,i / c_v )         Step 4
            slowdown                                                  

  E6        Compute time       C_i = κ_i · u_i · ( t_ref / s_v ) ·    Step 4
                               T_i                                    

  E7        Observed solve     Ta_i = C_i + R_i                       Step 4
            time                                                      

  E8        Calibration line   a_v = Σ_j ( T_j − T̄ )( Ta_j − Ta̅ ) /   Step 5
                               Σ_j ( T_j − T̄ )²                       

  E9        Speed estimate     ŝ_v = t_ref / a_v                      Step 5

  E10       Speed estimation   err_v = ( ŝ_v − s_v ) / s_v            Step 5
            error                                                     

  E11       Profile update     a_v ← ( 1 − γ_p ) · a_v + γ_p · a_new  Step 5

  E12       Expected time (4   FIX: Te_i = a_ref · T_i + r_ref (a_ref Step 6
            methods)           = t_ref)                               

  E13       Relative deviation D_i = \| Ta_i − Te_i \| / ( Te_i + ε ) Step 6

  E14       Tolerance          δ_i = max( δ_0, z_tol · σrel_i )       Step 6

  E15       VDF score          VDF_score_i = clip( D_i − δ_i, 0, 1 )  Step 6

  E16       Slowdown ratio     q_i = Ta_i / ( Te_i + ε )              Step 6

  E17       When the VDF layer A Sybil attacker is visible to the VDF Step 6
            can see a Sybil    layer only if κ − 1 \> δ, that is      
            attacker           k_conc \> c_v · ( 1 + δ )              

  E18       Spatial score      Spatial_i = clip( \| D_obs − V_avg ·   Step 7
                               Δt \| / ( V_avg · Δt + ε ), 0, 1 )     

  E19       Temporal score     CV_i = std( Δb_1 ... Δb_W ) / mean(    Step 7
                               Δb_1 ... Δb_W )                        

  E20       History score      History_i = 1 − exp( −λ · h_i )        Step 7

  E21       Category           MAD(S) = median( \| S_i − median(S) \| Step 7
            thresholds         )                                      

  E22       Softmax weights    w_g = exp( C_g − C_max ) / Σ_h exp(    Step 7
                               C_h − C_max )                          

  E23       Suspicion score    SS_i = Σ_g w_g · S_g,i, g ∈ { VDF,     Step 7
                               Spatial, Temporal, History }           

  E24       Moving threshold   T_ss = clip( median(B_SS) + 1.0 ·      Step 7
                               MAD(B_SS), 0.20, 0.80 )                

  E25       Forwarding counts  n_j = number of data packets sent to   Step 9
                               identity j as next hop in ( t − W_f, t 
                               \] (j is not the destination)          

  E26       Forwarding ratio   FR_j = ( f_j + α ) / ( n_j + α + β )   Step 9

  E27       Expected ratio     FRexp_j = max( 0.05, LQ_j² )           Step 9

  E28       Estimated drop     p̂\_j = clip( 1 − FR_j / FRexp_j, 0, 1  Step 9
            probability        )                                      

  E29       Confidence weight  w_j = 1 − exp( − n_j / n_0 )           Step 9

  E30       Black-hole score   BH_score_j = w_j · p̂\_j                Step 9

  E31       Burst ratio        BR_j = Lmax_j / ( n_j + ε )            Step 9

  E32       Delay deviation    DD_j = clip( \| d̄\_j − d̃ \| / ( d̃ + ε  Step 9
                               ), 0, 1 )                              

  E33       Black-hole         T_bh = clip( median(B_BH) + 1.0 ·      Step 9
            threshold          MAD(B_BH), 0.20, 0.80 )                

  E34       Gate to the        Send identity i to the CNN-LSTM if     Step 12
            CNN-LSTM           SS_i \> T_ss OR BH_score_i \> T_bh     

  E35       Detector loss      Loss = BCE_S + BCE_B                   Step 12

  E36       F-beta and         Fβ = ( 1 + β² ) · Prec · Rec / ( β² ·  Step 12
            thresholds         Prec + Rec ), β = 1.5                  

  E37       Combined malicious P_mal = 1 − ( 1 − P_S ) · ( 1 − P_B )  Step 12
            probability                                               

  E38       Trust update       Trust_i(t+1) = 0.7 · Trust_i(t) + 0.3  Step 12
                               · ( 1 − P_mal,i(t) ), Trust_i(0) = 1   

  E39       Security risk      sec_risk_n = max( BL_n, 1 − Trust_n,   Step 13
                               BH_score_n )                           

  E40       Router reward      r_hop = 0.40 · PDR_n − 0.25 ·          Step 13
                               delay_norm_n − 0.15 − 0.20 ·           
                               sec_risk_n                             

  E41       Learning target    y_target = r + γ · max over n′ of      Step 13
                               Q_target( s′\_n′ ) ( y_target = r at   
                               the end of a journey )                 

  E42       Detection metrics  FPR = FP / ( FP + TN ) FNR = FN / (    Step 14
                               FN + TP )                              

  E43       FPR by device      FPR_cls = FP_cls / ( FP_cls + TN_cls ) Step 14
            class and gap      (genuine identities whose true device  
                               class is cls)                          

  E44       PDR, BAR, DER      PDR = ( 1 / M ) · Σ_m d_m              Step 14

  E45       Confidence         95% CI = x̄ ± t(0.975, n − 1) · s / √n  Step 15
            interval                                                  
  -------------------------------------------------------------------------------

# Appendix C. Worked numeric examples

These examples let you test your code by hand. Use them as unit tests.

## C.1 Hardware normalisation

Assumptions for the example: t_ref = 0.020 ms per squaring, difficulty T
= 1500, no network delay (r = 0), no load noise (u = 1), tolerance δ =
0.05. The reference time is 1500 × 0.020 = 30 ms. In a real run the
network delay and the noise are not zero, and the CAL tolerance is
larger (about 0.16 if the calibration noise is 8 percent).

  ------------------------------------------------------------------------------
  **Case**   **Device   **k,   **Ta     **FIX: Te,  **CAL: Te,  **Reading**
             (s, c)**   κ**    (ms)**   D, score**  D, score**  
  ---------- ---------- ------ -------- ----------- ----------- ----------------
  Genuine H  H (1.0, 4) 1, 1   30       30, 0, 0    30, 0, 0    Both correct

  Genuine M  M (0.5, 2) 1, 1   60       30, 1.0,    60, 0, 0    FIX: false
                                        **0.95**                positive. CAL:
                                                                correct

  Genuine L  L (0.25,   1, 1   120      30, 3.0,    120, 0, 0   FIX: false
             1)                         **1.0**                 positive. CAL:
                                                                correct

  Sybil on M M (0.5, 2) 4, 2   120      30, 3.0,    60, 1.0,    CAL flags it.
                                        1.0         **0.95**    FIX cannot tell
                                                                it from a
                                                                genuine L

  Sybil on L L (0.25,   2, 2   240      30, 7.0,    120, 1.0,   CAL flags it
             1)                         1.0         **0.95**    

  Sybil on H H (1.0, 4) 4, 1   30       30, 0, 0    30, 0, 0    Not visible.
                                                                Enough cores
                                                                hide the
                                                                attacker.
                                                                Another layer
                                                                must catch it
  ------------------------------------------------------------------------------

The calibration of the class M vehicle (points at T = 100, 200, 400 with
Ta = 4, 8, 16 ms) gives the slope a_v = 0.04 ms per squaring, so ŝ_v =
0.020 / 0.040 = 0.5. This is also the output of Snippet 2.

[Figure not included in the Markdown copy. See the Word file.]

*Figure 2. Why a fixed expected time fails (illustrative values). The
dashed line is the fixed Te of the base paper. Genuine class M and L
devices lie far above it, so they would be flagged as Sybil.*

## C.2 Black-hole score

Assumptions: window W_f = 10 s, α = β = 1, n_0 = 5. FRexp = LQ². The
values are rounded.

  ----------------------------------------------------------------------------------------------------
  **Case**          **n_j**   **f_j**   **LQ**   **FR**   **FRexp**   **p̂**   **w_j**   **BH_score**
  ----------------- --------- --------- -------- -------- ----------- ------- --------- --------------
  Honest, good link 20        15        0.9      0.727    0.810       0.102   0.982     0.100

  Honest, weak link 20        7         0.6      0.364    0.360       0.000   0.982     0.000

  Black-hole, p = 1 20        0         0.9      0.045    0.810       0.944   0.982     **0.927**

  Gray-hole, p =    20        7         0.9      0.364    0.810       0.551   0.982     **0.541**
  0.5                                                                                   

  Black-hole, few   2         0         0.9      0.250    0.810       0.691   0.330     0.228
  packets                                                                               
  ----------------------------------------------------------------------------------------------------

Row 2 shows why the link-quality correction matters: an honest node at
the edge of the range forwards only 36 percent of its packets, yet it is
not blamed. Row 5 shows why confidence matters: with two observations
the score stays low and the identity is watched longer before a
decision.

# Appendix D. Code snippets (tested)

Both snippets were run before being put here. They need Python 3 and
NumPy only.

## Snippet 1. Benchmark one squaring on a real device (Step 2)

+-----------------------------------------------------------------------+
| \# Snippet 1: measure the time of one VDF squaring on a real device   |
| (Step 2)                                                              |
|                                                                       |
| import time, secrets, statistics, random                              |
|                                                                       |
| def is_prime(n, rounds=20):                                           |
|                                                                       |
|     if n \< 4:                                                        |
|                                                                       |
|         return n in (2, 3)                                            |
|                                                                       |
|     if n % 2 == 0:                                                    |
|                                                                       |
|         return False                                                  |
|                                                                       |
|     d, r = n - 1, 0                                                   |
|                                                                       |
|     while d % 2 == 0:                                                 |
|                                                                       |
|         d //= 2                                                       |
|                                                                       |
|         r += 1                                                        |
|                                                                       |
|     for \_ in range(rounds):                                          |
|                                                                       |
|         a = random.randrange(2, n - 1)                                |
|                                                                       |
|         x = pow(a, d, n)                                              |
|                                                                       |
|         if x in (1, n - 1):                                           |
|                                                                       |
|             continue                                                  |
|                                                                       |
|         for \_ in range(r - 1):                                       |
|                                                                       |
|             x = pow(x, 2, n)                                          |
|                                                                       |
|             if x == n - 1:                                            |
|                                                                       |
|                 break                                                 |
|                                                                       |
|         else:                                                         |
|                                                                       |
|             return False                                              |
|                                                                       |
|     return True                                                       |
|                                                                       |
| def rand_prime(bits):                                                 |
|                                                                       |
|     while True:                                                       |
|                                                                       |
|         c = random.getrandbits(bits) \| (1 \<\< (bits - 1)) \| 1      |
|                                                                       |
|         if is_prime(c):                                               |
|                                                                       |
|             return c                                                  |
|                                                                       |
| def squarings_time(n, T):                                             |
|                                                                       |
|     x = secrets.randbelow(n - 2) + 2                                  |
|                                                                       |
|     y = x                                                             |
|                                                                       |
|     t0 = time.perf_counter()                                          |
|                                                                       |
|     for \_ in range(T):                                               |
|                                                                       |
|         y = (y \* y) % n                                              |
|                                                                       |
|     return time.perf_counter() - t0                                   |
|                                                                       |
| n_bits = 2048 \# modulus size                                         |
|                                                                       |
| n_rsa = rand_prime(n_bits // 2) \* rand_prime(n_bits // 2)            |
|                                                                       |
| squarings_time(n_rsa, 200) \# warm-up                                 |
|                                                                       |
| T_bench = 1500                                                        |
|                                                                       |
| reps = \[squarings_time(n_rsa, T_bench) / T_bench for \_ in           |
| range(7)\]                                                            |
|                                                                       |
| t_dev = statistics.median(reps) \# seconds per squaring on this       |
| device                                                                |
|                                                                       |
| print(\"t_dev (microseconds per squaring):\", round(t_dev \* 1e6, 2)) |
|                                                                       |
| print(\"repeat spread (max-min)/median:\", round((max(reps) -         |
| min(reps)) / t_dev, 3))                                               |
|                                                                       |
| \# On the fastest device t_ref = t_dev. For another device d: s_d =   |
| t_ref / t_d.                                                          |
+-----------------------------------------------------------------------+

On the machine used to test it, this printed about 13.7 microseconds per
squaring for 2048 bits, with a repeat spread of about 2 percent. Your
device will differ. T = 500 to 3000 then takes roughly 7 to 41 ms, which
is comparable to the network round trip. This is the reason the
calibration line has an intercept (E8).

## Snippet 2. Calibration line and VDF score (Steps 5 and 6)

+-----------------------------------------------------------------------+
| \# Snippet 2: calibration line (E8), speed estimate (E9) and VDF      |
| score (E12 to E15) (Steps 5 and 6)                                    |
|                                                                       |
| import numpy as np                                                    |
|                                                                       |
| EPS = 1e-6                                                            |
|                                                                       |
| def fit_profile(T_list, Ta_list):                                     |
|                                                                       |
|     \"\"\"Least-squares line Ta = a\*T + r through the calibration    |
| points.\"\"\"                                                         |
|                                                                       |
|     T = np.asarray(T_list, float)                                     |
|                                                                       |
|     Ta = np.asarray(Ta_list, float)                                   |
|                                                                       |
|     a, r = np.polyfit(T, Ta, 1)                                       |
|                                                                       |
|     resid = Ta - (a \* T + r)                                         |
|                                                                       |
|     sigma = np.sqrt((resid \*\* 2).sum() / (len(T) - 2))              |
|                                                                       |
|     r = float(np.clip(r, 0.0, 0.5))                                   |
|                                                                       |
|     ok = (a \> 0) and (sigma \< 0.5 \* Ta.mean())                     |
|                                                                       |
|     return float(a), r, float(sigma), bool(ok)                        |
|                                                                       |
| def vdf_score(Ta, T, a, r, sigma_rel, delta0=0.05, z_tol=2.0):        |
|                                                                       |
|     \"\"\"Returns (Te, D, delta, score, q) for one puzzle             |
| answer.\"\"\"                                                         |
|                                                                       |
|     Te = a \* T + r \# expected time (E11)                            |
|                                                                       |
|     D = abs(Ta - Te) / (Te + EPS) \# relative deviation (E12)         |
|                                                                       |
|     delta = max(delta0, z_tol \* sigma_rel) \# tolerance (E13)        |
|                                                                       |
|     score = float(np.clip(D - delta, 0.0, 1.0)) \# VDF score (E14)    |
|                                                                       |
|     q = Ta / (Te + EPS) \# slowdown ratio (E15)                       |
|                                                                       |
|     return Te, D, delta, score, q                                     |
|                                                                       |
| if \_\_name\_\_ == \"\_\_main\_\_\":                                  |
|                                                                       |
|     # Example of Appendix C: t_ref = 0.020 ms per squaring, class M   |
| (s = 0.5), no network delay                                           |
|                                                                       |
|     t_ref = 0.020 \# ms                                               |
|                                                                       |
|     a_true = t_ref / 0.5                                              |
|                                                                       |
|     Ts = \[100, 100, 200, 200, 400, 400\]                             |
|                                                                       |
|     Tas = \[a_true \* T for T in Ts\] \# noise-free calibration       |
|                                                                       |
|     a, r, sigma, ok = fit_profile(Ts, Tas)                            |
|                                                                       |
|     print(\"a (ms/squaring) =\", round(a, 4), \" r =\", round(r, 4),  |
| \" s_hat =\", round(t_ref / a, 3), \" ok =\", ok)                     |
|                                                                       |
|     T = 1500                                                          |
|                                                                       |
|     for name, Ta in \[(\"genuine M\", 60.0), (\"Sybil M, k=4 on 2     |
| cores\", 120.0)\]:                                                    |
|                                                                       |
|         print(name, \[round(x, 3) for x in vdf_score(Ta, T, a, r,     |
| sigma_rel=0.0)\])                                                     |
+-----------------------------------------------------------------------+

Expected output for the built-in example: slope 0.04, intercept 0, speed
estimate 0.5, genuine class M score 0, and Sybil on class M score 0.95
with slowdown ratio 2.

# Appendix E. Checklist, risks, paper mapping, glossary

## E.1 Master checklist

  --------------------------------------------------------------------------
  **Step**   **Must be true before moving on**
  ---------- ---------------------------------------------------------------
  0          Tag v0-base reproduces the base result on seed 1. config.yaml
             holds all parameters. Defects logged.

  1          Vehicle count within 5 percent of N. RSU ids 0, 1, 2, coverage
             at least 90 percent. Distance check to 1 m in the SUMO frame.

  2          Class shares within 3 points of the mix. Benchmark repeat
             spread below 10 percent.

  3          Attacker count equals round(ρ × N). Labels match the scenario
             table.

  4          Ta differs between classes and grows linearly with T. No Ta =
             Te fallback remains. Sybil Ta ≈ κ × honest Ta.

  5          Median \|err_v\| small, no class bias, fewer than 2 percent
             invalid profiles.

  6          Mix-0: methods agree. Mix-2: FIX flags M and L, CAL and ORC do
             not. Scores in \[0, 1\].

  7          Regression: FIX with Mix-0 matches the base pipeline.
             Thresholds in range.

  8          p = 1 attackers drop everything they receive. Packet counts add
             up.

  9          Honest median BH score near 0. Black-hole scores rise with n_j.
             No ground truth in any column.

  10         No NaN inputs. Dictionary and files agree. Every row traceable.

  11         Zero group overlap across splits. Shapes n × 7 × 29. Leakage
             report all ticked.

  12         40,930 parameters. Thresholds from validation only. FPR by
             class reported.

  13         No-attack delivery near 1 for all routers. R1 falls with ρ × p.
             R4 curve flattens.

  14         All six experiments run with at least the planned seeds. All
             four systems V0 to V3 reported.

  15         Every number in the text is in a table or figure. One script
             regenerates everything.

  16         Tests pass on a fresh clone.
  --------------------------------------------------------------------------

## E.2 Risks and limits (state them in the paper)

  ------------------------------------------------------------------------
  **Risk or limit**        **Effect**           **What to do**
  ------------------------ -------------------- --------------------------
  Attackers with enough    C1 cannot detect     Report per-scenario
  cores (k ≤ c) are        them. Other layers   recall. Say it plainly.
  invisible to the VDF     must.                
  layer (E17).                                  

  Sandbagging during       The profile is too   E6 measures it.
  calibration.             slow and the VDF     Recalibration with the
                           clue is weaker.      drift flag reduces it. Do
                                                not claim it is solved.

  Declared class in the    CLS can be fooled.   This is why CAL is
  certificate can be                            proposed. E6 shows it.
  false.                                        

  Simulation only, assumed Results may differ   Use measured ratios where
  device ratios.           on real vehicles.    possible. State that the
                                                ratios are assumptions if
                                                not.

  Static topology during a Slight idealisation  State it. Journeys last
  journey (D9).            of routing.          well under a second.

  Observers are assumed    Forged reports could State it in the threat
  honest, and the fog node frame or hide a      model. Median over several
  and the CA are trusted.  node.                observers is an extension,
                                                not part of this paper.

  Expected ratio LQ² is a  Some honest nodes    Calibrate on honest runs
  model.                   may be mis-scored.   (Step 9). Report the
                                                effect.

  Feedback in the History  Early wrong flags    Known limit of the base
  score.                   raise later scores.  design. Mention it.

  Run time.                A full campaign may  Time one run first. Keep
                           not fit the time.    at least 5 seeds for
                                                tested comparisons.
  ------------------------------------------------------------------------

## E.3 Which step feeds which section of the paper

  -----------------------------------------------------------------------
  **Paper section**       **Written from**
  ----------------------- -----------------------------------------------
  Introduction and        Part 1.1 to 1.3 (problem, two gaps), plus your
  related work            own reading.

  Problem formulation and Part 1.5, Step 3, and the draft of Section 3
  threat model            already in your manuscript file.

  Proposed framework      Steps 4 to 7 (C1 and Layer 1, condensed), Steps
                          8 and 9 (C2), Steps 12 and 13 (detector, trust,
                          router).

  Experimental setup      Steps 1 to 3, 10, 11, and the run plan of Step
                          14. Add the AI-tool disclosure here.

  Results and discussion  Step 14 (E1 to E6) and Step 15 tables and
                          figures.

  Limitations and         Appendix E.2.
  conclusion              

  Data availability       Steps 10 and 16.
  -----------------------------------------------------------------------

## E.4 Glossary

  -----------------------------------------------------------------------
  **Term**           **Simple meaning**
  ------------------ ----------------------------------------------------
  VANET              A network of cars and roadside units that talk by
                     radio.

  OBU, RSU           On-board unit (the computer in a car). Roadside unit
                     (a radio box on the road).

  Fog node           A small server near the road that checks vehicles
                     and runs the detection. It talks to the RSUs.

  CA                 Certificate Authority: the trusted office that
                     registers vehicles and issues certificates and
                     pseudonyms.

  Pseudonym          A temporary identity that hides who is driving. A
                     Sybil attacker misuses several at once.

  Sybil attack       One physical vehicle pretends to be many.

  VDF                Verifiable Delay Function: a puzzle that needs a
                     known number of sequential steps and cannot be sped
                     up by parallel work. The answer is easy to check.

  Calibration        Measuring a device's own speed once, with small
                     puzzles, so that its normal time is known.

  Black-hole,        A vehicle that drops all (black) or some (gray) of
  gray-hole          the data packets it should pass on.

  Watchdog (passive  The sender listens to see whether the next hop
  observation)       passes the packet on.

  Link quality (LQ)  The share of recent beacons received from a
                     neighbour. A proxy for how good the radio link is.

  False positive,    An honest vehicle wrongly flagged; an attacker
  false negative     missed.

  Precision, recall, Of the flagged ones, how many are real; of the real
  F1                 ones, how many were found; and the balance of both.

  ROC-AUC, PR-AUC    Summary scores of a detector over all thresholds.
                     PR-AUC is better when attackers are rare.

  CNN-LSTM           A neural network that finds patterns in short
                     windows (CNN) and over time (LSTM).

  DQN                Deep Q-Network: a reinforcement-learning agent that
                     learns by trial which next hop gives the best
                     long-term reward.

  PDR                Packet delivery ratio: the share of packets that
                     reach the destination.

  Leakage            Information from the test set or from the answers
                     sneaking into training, which makes results look
                     better than they are.

  Seed               A number that fixes the randomness of one
                     simulation, so that it can be repeated.

  Ablation           Removing one part of the system to see how much it
                     contributed.
  -----------------------------------------------------------------------
