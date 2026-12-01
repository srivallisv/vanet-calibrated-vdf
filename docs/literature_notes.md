# Literature notes for the paper (Claude, 2026-12-01)

Status: V = verified from the publisher/arXiv/PMC page during this session; C = canonical reference (well known, check
DOI when formatting); ? = details still to confirm. Use only V/C entries in the submitted paper.

## Closest prior work (must be discussed and positioned against)
1. [V] Hadri H., Ouadou M., Minaoui K. "A Novel Approach to Sybil Attack Detection in VANETs Using Verifiable Delay Functions
   and Hierarchical Fog-Cloud Architecture." J. Cybersecurity and Privacy 6(2):59, 2026. doi:10.3390/jcp6020059.
   VDF challenge-response verified at fog nodes + spatiotemporal suspicion + ML. Treats OBU heterogeneity by giving
   low-end units lower difficulty (three hardware classes; the text does not say how the class is established - declared,
   not measured per vehicle); adjusts difficulty when computation is faster than expected; does NOT consider attackers
   who slow down during calibration/registration (sandbagging); no black holes; baselines partly copied from literature.
   -> Our differences: per-vehicle measured calibration (no declared class, so no class cheating), explicit fairness
   evaluation by class (E1), sandbagging threat + two-sided check (E6/E6b), black-hole/gray-hole integration and routing.
2. [V] Rajendra Y., Subramanian V., Shukla S.K. "Sybil attack detection in ultra-dense VANETs using verifiable delay
   functions." Peer-to-Peer Networking and Applications 17(3):1645-1666, 2024. doi:10.1007/s12083-024-01673-3.
   VDF chains signed by RSUs/vehicles as tamper-proof trajectories; heterogeneity of device speed not discussed.
3. [V] Baza M., Nabil M., Bewermeier N., Fidan K., Mahmoud M., Abdallah M. "Detecting Sybil Attacks using Proofs of Work
   and Location in VANETs." arXiv:1904.05845 (journal version ? - check IEEE TDSC 2022). RSU location proofs + PoW,
   trajectory overlap; our "trajectory clustering (PoW+location)" baseline.
4. [V] Khan M.S.T., Utsho M.S.A., Jahan M. "A Robust Framework for Sybil Attack Detection in Vehicular Ad Hoc Networks."
   arXiv:2606.11667 (2026). Fréchet distance + DBSCAN on RSU-signed trajectories, no puzzles; argues puzzles disadvantage
   weak hardware (motivates C1); no black holes.
5. [V] Yao Y. et al. "Voiceprint: A Novel Sybil Attack Detection Method Based on RSSI for VANETs." IEEE/IFIP DSN 2017,
   pp. 591-602. doi:10.1109/DSN.2017.10. Our RSSI-DTW baseline.
6. [V] Youness N., Mostafa A., Sobh M.A., Bahaa A.M., Nagaty K. "VeMisNet: Enhanced Feature Engineering for Deep
   Learning-Based Misbehavior Detection in VANETs." J. Sensor and Actuator Networks 14(5):100, 2025.
   doi:10.3390/jsan14050100. Bi-LSTM on VeReMi Extension; our VeMisNet-style baseline.
7. [V] Chen Y., Lai Y., Zeng C. "Sybil attack detection and traceability scheme based on temporal heterogeneous graph
   attention networks." J. Network and Computer Applications 242:104261, 2025.
8. [V] Morton T.L., Borah A., Paranjothi A. "Trust-Aware Sybil Attack Detection for Resilient Vehicular Communication."
   arXiv:2411.07520 (published in Internet Technology Letters, doi:10.1002/itl2.617 ? - confirm).
9. [?] Sultana et al. "Cooperative approach for data-centric and node-centric misbehavior detection in VANET."
   Vehicular Communications 2024, article 100855 (doi:10.1016/j.vehcom.2024.100855) - confirm authors.

## Black hole / gray hole and secure routing
10. [V] Liu B., Xu G., Xu G., Wang C., Zuo P. "Deep Reinforcement Learning-Based Intelligent Security Forwarding Strategy
    for VANET." Sensors 23(3):1204, 2023. doi:10.3390/s23031204. Our R5 baseline.
11. [V] Amalia A. et al. "A Deep-Learning-Based Secure Routing Protocol to Avoid Blackhole Attacks in VANETs."
    Sensors 23(19):8224, 2023. doi:10.3390/s23198224.
12. [V] Arízaga-Silva J.A. et al. "Machine Learning-Powered IDS for Gray Hole Attack Detection in VANETs."
    World Electric Vehicle Journal 16(9):526, 2025. doi:10.3390/wevj16090526. NS-3/AODV, flow features, RF F1 0.99
    on one attacker, drop rate not stated - contrast: we vary p 0.3-1.0 and report the hard low-p case.
13. [V] Sensors 22(5):1897, 2022, "An Efficient Dynamic Solution for the Detection and Prevention of Black Hole Attack
    in VANETs" (doi:10.3390/s22051897) - authors to fill.
14. [V] Sarker O., Shen H., Babar M.A. "Reinforcement Learning Based Neighbour Selection for VANET with Adaptive Trust
    Management." arXiv:2310.00635 (2023).
15. [C] Marti S. et al. "Mitigating routing misbehavior in mobile ad hoc networks." MobiCom 2000 (watchdog baseline).

## Foundations and tools
16. [C] Boneh D., Bonneau J., Bünz B., Fisch B. "Verifiable Delay Functions." CRYPTO 2018.
17. [C] Wesolowski B. "Efficient Verifiable Delay Functions." EUROCRYPT 2019.  18. [C] Pietrzak K. "Simple Verifiable Delay Functions." ITCS 2019.
19. [C] Sommer C., German R., Dressler F. "Bidirectionally Coupled Network and Road Traffic Simulation for Improved IVC
    Analysis." IEEE Trans. Mobile Computing 10(1):3-15, 2011 (Veins).
20. [C] Lopez P.A. et al. "Microscopic Traffic Simulation using SUMO." IEEE ITSC 2018.
21. [C] van der Heijden R.W. et al. "VeReMi: A Dataset for Comparable Evaluation of Misbehavior Detection in VANETs." SecureComm 2018.
22. [C] Mnih V. et al. "Human-level control through deep reinforcement learning." Nature 518:529-533, 2015 (DQN).
23. [C] Douceur J.R. "The Sybil Attack." IPTPS 2002.  24. [C] Holm S. 1979, Scand. J. Statistics 6:65-70.  25. [C] Wilcoxon F. 1945, Biometrics Bulletin 1(6):80-83.

## Planned Table 1 (comparison with related work)
Columns: Sybil detection | resource test (PoW/VDF) | hardware heterogeneity handled (how) | robust to calibration
sandbagging | black/gray-hole detection | secure routing | ML model | evaluation (simulator, seeds, fair re-implemented baselines).
Rows: 1, 2, 3, 4, 5, 6, 7, 10, 11, 12, ICCSI 2026 base paper (ours), this work.

## Still to search
More 2024-2026 papers in Vehicular Communications / IEEE TVT / IEEE TITS / IEEE IoT-J on (a) Sybil detection,
(b) black/gray hole detection with forwarding statistics, (c) DRL secure routing; a recent VANET security survey.
