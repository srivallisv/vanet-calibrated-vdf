#include "FogNode.h"
#include <iomanip>
#include <cmath>
#include <sstream>
#include <algorithm>

namespace vanet_c1c2 {

Define_Module(FogNode);

FogNode::FogNode()
    : logInitialized(false)
    , difficultyScale(10)
    , timeoutDuration(5.0)
    , dMin(1.0)
    , nextPuzzleId(0)
    , rosterLoaded(false)
{
    for (int r = 0; r < 3; ++r) {
        rsuPuzzleTimers[r] = nullptr;
    }
}

FogNode::~FogNode()
{
    for (int r = 0; r < 3; ++r) {
        if (rsuPuzzleTimers[r]) cancelAndDelete(rsuPuzzleTimers[r]);
    }
    for (auto& pair : timeoutTimers) {
        if (pair.second) cancelAndDelete(pair.second);
    }
    timeoutTimers.clear();

    if (beaconLog.is_open()) beaconLog.close();
    if (lqLog.is_open()) lqLog.close();
    if (vdfLog.is_open()) vdfLog.close();
}

void FogNode::initialize()
{
    logDir = par("logDir").stdstringValue();
    difficultyScale = par("difficultyScale").intValue();
    timeoutDuration = par("timeout").doubleValue();
    dMin = par("dMin").doubleValue();

    // Extract runId from logDir (e.g., "logs/s01_n150_r20_m1_aMIX_pMIX" -> "s01_n150_r20_m1_aMIX_pMIX")
    runId = logDir;
    size_t lastSlash = runId.find_last_of("/\\");
    if (lastSlash != std::string::npos) {
        runId = runId.substr(lastSlash + 1);
    }

    initLoggers();
    loadRoster();

    // Schedule 10-second periodic puzzle broadcasts staggered across RSUs:
    // RSU 0: t = 10.000 s
    // RSU 1: t = 10.000 + 3.333333 s = 13.333333 s
    // RSU 2: t = 10.000 + 6.666667 s = 16.666667 s
    for (int r = 0; r < 3; ++r) {
        std::string timerName = "rsuPuzzleTimer_" + std::to_string(r);
        rsuPuzzleTimers[r] = new cMessage(timerName.c_str(), r);
        double offset = r * (10.0 / 3.0);
        scheduleAt(simTime() + 10.0 + offset, rsuPuzzleTimers[r]);
    }
}

void FogNode::initLoggers()
{
    if (logInitialized) return;

    // 1. beacons.csv
    std::string bPath = logDir + "/beacons.csv";
    std::ifstream checkB(bPath);
    bool needBHeader = (!checkB.good() || checkB.peek() == std::ifstream::traits_type::eof());
    checkB.close();

    beaconLog.open(bPath, std::ios::out | std::ios::app);
    if (needBHeader && beaconLog.is_open()) {
        beaconLog << "t,pos_time,identity_id,phys_id,seq_num,rsu_id,claimed_x,claimed_y,claimed_speed,claimed_heading,dist_to_rsu,rssi_dbm,beacon_interval,pos_jump,heading_change,neighbor_count,rsu_density,mean_area_speed,spatial_score\n";
    }

    // 2. link_quality.csv
    std::string lPath = logDir + "/link_quality.csv";
    std::ifstream checkL(lPath);
    bool needLHeader = (!checkL.good() || checkL.peek() == std::ifstream::traits_type::eof());
    checkL.close();

    lqLog.open(lPath, std::ios::out | std::ios::app);
    if (needLHeader && lqLog.is_open()) {
        lqLog << "t,identity_id,rsu_id,rssi_dbm,lq_estimate\n";
    }

    // 3. vdf_events.csv
    std::string vPath = logDir + "/vdf_events.csv";
    std::ifstream checkV(vPath);
    bool needVHeader = (!checkV.good() || checkV.peek() == std::ifstream::traits_type::eof());
    checkV.close();

    vdfLog.open(vPath, std::ios::out | std::ios::app);
    if (needVHeader && vdfLog.is_open()) {
        vdfLog << "run_id,puzzle_id,rsu_id,identity_id,phys_id,t_send,t_recv,T,Ta,C,R,valid,no_response,in_range,k_conc,kappa,device_class,true_speed_factor,load_factor_u,dist_to_rsu,rssi_dbm,Dn,Sn,Ln\n";
    }

    logInitialized = true;
}

void FogNode::loadRoster()
{
    if (rosterLoaded) return;
    std::string attPath = logDir + "/attackers.csv";
    std::ifstream attFile(attPath);
    if (attFile.good()) {
        std::string line;
        if (std::getline(attFile, line)) {
            // Header: phys_id,identity_ids,k,scenario,p,device_class,true_speed_factor,y_sybil,y_bh,y_mal
            while (std::getline(attFile, line)) {
                if (line.empty()) continue;
                std::stringstream ss(line);
                std::string pid, idList, kStr, scen, pStr, devClass, speedStr;
                std::getline(ss, pid, ',');
                std::getline(ss, idList, ',');
                std::getline(ss, kStr, ',');
                std::getline(ss, scen, ',');
                std::getline(ss, pStr, ',');
                std::getline(ss, devClass, ',');
                std::getline(ss, speedStr, ',');

                IdentityRosterInfo info;
                info.physId = pid;
                info.deviceClass = devClass.empty() ? "H" : devClass;
                info.trueSpeedFactor = speedStr.empty() ? 1.0 : std::stod(speedStr);
                info.k = std::stoi(kStr);

                std::stringstream idSS(idList);
                std::string singleId;
                while (std::getline(idSS, singleId, ';')) {
                    if (!singleId.empty()) {
                        roster[singleId] = info;
                    }
                }
                roster[pid] = info;
            }
        }
        attFile.close();
    }
    rosterLoaded = true;
}

void FogNode::purgeOldRecords(double currentTime)
{
    double cutoff = currentTime - 70.0;
    for (auto& pair : rsuBeacons) {
        while (!pair.second.empty() && pair.second.front().t < cutoff) {
            pair.second.pop_front();
        }
    }
}

void FogNode::handleMessage(cMessage* msg)
{
    for (int r = 0; r < 3; ++r) {
        if (msg == rsuPuzzleTimers[r]) {
            issuePuzzleForRsu(r);
            scheduleAt(simTime() + 10.0, rsuPuzzleTimers[r]);
            return;
        }
    }

    if (msg->isSelfMessage() && std::string(msg->getName()) == "PUZZLE_TIMEOUT") {
        int pid = msg->getKind();
        handlePuzzleTimeout(pid);
        timeoutTimers.erase(pid);
        delete msg;
        return;
    }

    // 1. Handle incoming VDF Answer Event from RSU
    VdfAnswerEventMessage* ans = dynamic_cast<VdfAnswerEventMessage*>(msg);
    if (ans != nullptr) {
        double t_rx = simTime().dbl();
        int pid = ans->getPuzzleId();
        double t_send = ans->getSendTime().dbl();
        double Ta = t_rx - t_send;
        double C = ans->getComputeTimeC();
        double R = Ta - C;
        int T = ans->getDifficultyT();
        std::string id = ans->getIdentityId();
        std::string phys = ans->getPhysId();
        int rsu = ans->getRsuId();
        double dist = ans->getDistToRsu();
        double rssi = ans->getRssiDbm();

        double Dn = 0.0, Sn = 0.0, Ln = 0.0;
        auto pit = activePuzzles.find(pid);
        if (pit != activePuzzles.end()) {
            pit->second.answeredIdentities.insert(id);
            Dn = pit->second.Dn;
            Sn = pit->second.Sn;
            Ln = pit->second.Ln;
        }

        if (vdfLog.is_open()) {
            vdfLog << runId << ","
                   << pid << ","
                   << rsu << ","
                   << id << ","
                   << phys << ","
                   << std::fixed << std::setprecision(4) << t_send << ","
                   << std::fixed << std::setprecision(4) << t_rx << ","
                   << T << ","
                   << std::fixed << std::setprecision(6) << Ta << ","
                   << std::fixed << std::setprecision(6) << C << ","
                   << std::fixed << std::setprecision(6) << R << ","
                   << 1 << "," // valid
                   << 0 << "," // no_response
                   << 1 << "," // in_range
                   << ans->getKConc() << ","
                   << std::fixed << std::setprecision(4) << ans->getKappa() << ","
                   << ans->getDeviceClass() << ","
                   << std::fixed << std::setprecision(6) << ans->getTrueSpeedFactor() << ","
                   << std::fixed << std::setprecision(6) << ans->getLoadFactorU() << ","
                   << std::fixed << std::setprecision(2) << dist << ","
                   << std::fixed << std::setprecision(2) << rssi << ","
                   << std::fixed << std::setprecision(4) << Dn << ","
                   << std::fixed << std::setprecision(4) << Sn << ","
                   << std::fixed << std::setprecision(4) << Ln << "\n";
        }

        delete msg;
        return;
    }

    // 2. Handle incoming Beacon Event from RSU
    BeaconEventMessage* evt = dynamic_cast<BeaconEventMessage*>(msg);
    if (evt != nullptr) {
        double t = evt->getReceptionTime().dbl();
        std::string id = evt->getIdentityId();
        std::string phys = evt->getPhysId();
        int rsu = evt->getRsuId();
        double x = evt->getClaimedX();
        double y = evt->getClaimedY();
        double speed = evt->getClaimedSpeed();
        double heading = evt->getClaimedHeading();
        double dist = evt->getDistToRsu();
        double rssi = evt->getRssiDbm();

        purgeOldRecords(t);

        // Compute rolling temporal features
        double bInterval = 1.0;
        double pJump = 0.0;
        double hChange = 0.0;
        double spatialScore = 0.0;
        int sNum = evt->getSequenceNumber();

        auto it = idStates.find(id);
        if (it != idStates.end() && it->second.hasPrior) {
            if (sNum == it->second.lastSeqNum) {
                // Duplicate reception of the exact same beacon at another RSU (Decision D3.3)
                bInterval = std::max(0.001, t - it->second.lastBeaconTime);
                pJump = 0.0;
                hChange = 0.0;
                spatialScore = it->second.lastSpatialScore;
            } else {
                bInterval = std::max(0.001, t - it->second.lastBeaconTime);
                double dx = x - it->second.lastX;
                double dy = y - it->second.lastY;
                pJump = std::sqrt(dx * dx + dy * dy);
                hChange = std::abs(heading - it->second.lastHeading);
                while (hChange > 180.0) hChange = std::abs(360.0 - hChange);

                // Layer-1 Spatial Score (Equation E18) with small-displacement floor d_min (Decision D4.9)
                double dt = evt->getPosTime() - it->second.lastPosTime;
                if (dt <= 0.0) {
                    dt = std::max(0.0001, t - it->second.lastBeaconTime);
                }
                double v_avg = 0.5 * (speed + it->second.lastSpeed);
                double expected_dist = v_avg * dt;
                double denom = std::max(expected_dist, dMin);
                spatialScore = std::abs(pJump - expected_dist) / denom;
                spatialScore = std::min(1.0, std::max(0.0, spatialScore));

                it->second.lastSeqNum = sNum;
                it->second.lastBeaconTime = t;
                it->second.lastPosTime = evt->getPosTime();
                it->second.lastX = x;
                it->second.lastY = y;
                it->second.lastSpeed = speed;
                it->second.lastHeading = heading;
                it->second.lastSpatialScore = spatialScore;
            }
        } else {
            idStates[id] = {sNum, t, evt->getPosTime(), x, y, speed, heading, 0.0, true, t};
        }

        // Record beacon in RSU history for density, speed, threat, and timeout resolution
        rsuBeacons[rsu].push_back({t, id, phys, x, y, speed, spatialScore, dist});

        // Calculate area density and speed for the last 1.0s window
        std::set<std::string> distinctInRsu;
        int neighborCount = 0;
        double speedSum = 0.0;
        int count1s = 0;
        double cutoff1s = t - 1.0;

        for (const auto& rec : rsuBeacons[rsu]) {
            if (rec.t >= cutoff1s) {
                distinctInRsu.insert(rec.identityId);
                speedSum += rec.speed;
                count1s++;
                double distSq = (rec.x - x) * (rec.x - x) + (rec.y - y) * (rec.y - y);
                if (distSq <= 300.0 * 300.0 && rec.identityId != id) {
                    neighborCount++;
                }
            }
        }

        double rsuDensity = std::min(1.0, static_cast<double>(distinctInRsu.size()) / 300.0);
        double meanSpeed = count1s == 0 ? 0.0 : (speedSum / count1s);
        double meanAreaSpeed = std::min(1.0, meanSpeed / 13.9);

        // Empirical link quality [0, 1] from RSSI: -98 dBm (noise floor) to -65 dBm (strong)
        double lq = std::min(1.0, std::max(0.0, (rssi - (-98.0)) / ((-65.0) - (-98.0))));

        // Write to beacons.csv with high precision to eliminate rounding noise in spatial scoring
        if (beaconLog.is_open()) {
            beaconLog << std::fixed << std::setprecision(6)
                      << t << ","
                      << std::setprecision(4) << evt->getPosTime() << ","
                      << id << ","
                      << phys << ","
                      << evt->getSequenceNumber() << ","
                      << rsu << ","
                      << std::setprecision(6) << x << ","
                      << std::setprecision(6) << y << ","
                      << std::setprecision(6) << speed << ","
                      << std::setprecision(4) << heading << ","
                      << dist << ","
                      << rssi << ","
                      << bInterval << ","
                      << pJump << ","
                      << hChange << ","
                      << neighborCount << ","
                      << rsuDensity << ","
                      << meanAreaSpeed << ","
                      << std::setprecision(6) << spatialScore << "\n";
        }

        // Write to link_quality.csv
        if (lqLog.is_open()) {
            lqLog << std::fixed << std::setprecision(4)
                  << t << ","
                  << id << ","
                  << rsu << ","
                  << rssi << ","
                  << lq << "\n";
        }

        delete msg;
        return;
    }

    delete msg;
}

void FogNode::issuePuzzleForRsu(int rsu)
{
    double curT = simTime().dbl();
    purgeOldRecords(curT);

    // 1. Density Dn and Mean Speed Sn over recent window [curT - 2.0, curT]
    std::set<std::string> distinct2s;
    double speedSum = 0.0;
    int count2s = 0;
    double cutoff2s = curT - 2.0;

    // 2. Threat Level Ln: share of distinct identities seen in [curT - 60.0, curT] whose median spatial score > 0.5 (Decision D4.8)
    std::set<std::string> distinct60s;
    std::map<std::string, std::vector<double>> scores60s;
    double cutoff60s = curT - 60.0;

    for (const auto& rec : rsuBeacons[rsu]) {
        if (rec.t >= cutoff2s) {
            distinct2s.insert(rec.identityId);
            speedSum += rec.speed;
            count2s++;
        }
        if (rec.t >= cutoff60s) {
            distinct60s.insert(rec.identityId);
            scores60s[rec.identityId].push_back(rec.spatialScore);
        }
    }

    int threatCount = 0;
    for (auto& pair : scores60s) {
        auto& scores = pair.second;
        std::sort(scores.begin(), scores.end());
        size_t n = scores.size();
        double medianScore = 0.0;
        if (n % 2 == 1) {
            medianScore = scores[n / 2];
        } else {
            medianScore = 0.5 * (scores[(n / 2) - 1] + scores[n / 2]);
        }
        if (medianScore > 0.5) {
            threatCount++;
        }
    }

    double Dn = std::min(1.0, static_cast<double>(distinct2s.size()) / 300.0);
    double meanSpeed = count2s == 0 ? 0.0 : (speedSum / count2s);
    double Sn = std::min(1.0, meanSpeed / 13.9);
    double Ln = scores60s.empty() ? 0.0 : (static_cast<double>(threatCount) / static_cast<double>(scores60s.size()));

    // Equation E3: factor and difficulty T scaled by difficultyScale (Decision D4.7)
    double factor = std::min(1.0, std::max(0.0, 0.45 * Dn + 0.35 * Ln + 0.20 * (1.0 - Sn)));
    int T = difficultyScale * static_cast<int>(std::round(500.0 + 2500.0 * factor));

    int pid = ++nextPuzzleId;

    // Store active puzzle
    ActivePuzzle ap;
    ap.puzzleId = pid;
    ap.rsuId = rsu;
    ap.sendTime = simTime();
    ap.difficultyT = T;
    ap.Dn = Dn;
    ap.Sn = Sn;
    ap.Ln = Ln;
    activePuzzles[pid] = ap;

    // Schedule timeout at sendTime + timeoutDuration (e.g. 5.0s)
    cMessage* tout = new cMessage("PUZZLE_TIMEOUT");
    tout->setKind(pid);
    timeoutTimers[pid] = tout;
    scheduleAt(simTime() + timeoutDuration, tout);

    // Send puzzle message to RSU via wired link
    VdfPuzzleMessage* pmsg = new VdfPuzzleMessage("VDF_PUZZLE");
    pmsg->setPuzzleId(pid);
    pmsg->setRsuId(rsu);
    pmsg->setSendTime(simTime());
    pmsg->setDifficultyT(T);
    pmsg->setRsuDensity(Dn);
    pmsg->setMeanSpeed(Sn);
    pmsg->setThreatLevel(Ln);

    send(pmsg, "toRsu$o", rsu);
}

void FogNode::handlePuzzleTimeout(int pid)
{
    auto pit = activePuzzles.find(pid);
    if (pit == activePuzzles.end()) return;

    ActivePuzzle ap = pit->second;
    int rsu = ap.rsuId;
    double t_send = ap.sendTime.dbl();
    double t_timeout = t_send + timeoutDuration;

    // Collect all identities that sent a beacon received by this RSU within [t_send - 1.0, t_send + 1.0]
    double winStart = t_send - 1.0;
    double winEnd = t_send + 1.0;
    std::map<std::string, const RsuBeaconEntry*> inRangeCandidates;

    for (const auto& rec : rsuBeacons[rsu]) {
        if (rec.t >= winStart && rec.t <= winEnd) {
            // Identity must have been active in the network at or before puzzle send time
            auto sit = idStates.find(rec.identityId);
            if (sit != idStates.end() && sit->second.firstBeaconTime > t_send + 0.005) {
                continue; // Spawned after puzzle was broadcast
            }
            auto candIt = inRangeCandidates.find(rec.identityId);
            if (candIt == inRangeCandidates.end() || std::abs(rec.t - t_send) < std::abs(candIt->second->t - t_send)) {
                inRangeCandidates[rec.identityId] = &rec;
            }
        }
    }

    // 1. In-range identities that did NOT respond within 2.0s: no_response = 1, in_range = 1
    for (const auto& pair : inRangeCandidates) {
        const std::string& id = pair.first;
        if (ap.answeredIdentities.count(id) == 0) {
            const RsuBeaconEntry* nearest = pair.second;
            std::string phys = nearest->physId;
            std::string devClass = "H";
            double trueSpeed = 1.0;
            int k = 1;

            auto rit = roster.find(id);
            if (rit != roster.end()) {
                phys = rit->second.physId;
                devClass = rit->second.deviceClass;
                trueSpeed = rit->second.trueSpeedFactor;
                k = rit->second.k;
            }

            int cores = (devClass == "H") ? 4 : ((devClass == "M") ? 2 : 1);
            double kappa = std::max(1.0, static_cast<double>(k) / static_cast<double>(cores));

            if (vdfLog.is_open()) {
                vdfLog << runId << ","
                       << pid << ","
                       << rsu << ","
                       << id << ","
                       << phys << ","
                       << std::fixed << std::setprecision(4) << t_send << ","
                       << std::fixed << std::setprecision(4) << t_timeout << ","
                       << ap.difficultyT << ","
                       << std::fixed << std::setprecision(6) << timeoutDuration << "," // Ta = timeout on timeout
                       << std::fixed << std::setprecision(6) << 0.0 << "," // C unobserved
                       << std::fixed << std::setprecision(6) << 0.0 << "," // R unobserved
                       << 0 << "," // valid = 0
                       << 1 << "," // no_response = 1
                       << 1 << "," // in_range = 1
                       << k << ","
                       << std::fixed << std::setprecision(4) << kappa << ","
                       << devClass << ","
                       << std::fixed << std::setprecision(6) << trueSpeed << ","
                       << std::fixed << std::setprecision(6) << 1.0 << ","
                       << std::fixed << std::setprecision(2) << nearest->distToRsu << ","
                       << std::fixed << std::setprecision(2) << -100.0 << ","
                       << std::fixed << std::setprecision(4) << ap.Dn << ","
                       << std::fixed << std::setprecision(4) << ap.Sn << ","
                       << std::fixed << std::setprecision(4) << ap.Ln << "\n";
            }
        }
    }

    // 2. Active identities in the network outside RSU range in +/- 1s: log with in_range = 0
    double activeCutoff = t_send - 10.0;
    for (const auto& idPair : idStates) {
        const std::string& id = idPair.first;
        if (idPair.second.lastBeaconTime >= activeCutoff) {
            // If neither answered nor in-range of this RSU:
            if (ap.answeredIdentities.count(id) == 0 && inRangeCandidates.count(id) == 0) {
                std::string phys = id;
                std::string devClass = "H";
                double trueSpeed = 1.0;
                int k = 1;

                auto rit = roster.find(id);
                if (rit != roster.end()) {
                    phys = rit->second.physId;
                    devClass = rit->second.deviceClass;
                    trueSpeed = rit->second.trueSpeedFactor;
                    k = rit->second.k;
                }

                int cores = (devClass == "H") ? 4 : ((devClass == "M") ? 2 : 1);
                double kappa = std::max(1.0, static_cast<double>(k) / static_cast<double>(cores));

                if (vdfLog.is_open()) {
                    vdfLog << runId << ","
                           << pid << ","
                           << rsu << ","
                           << id << ","
                           << phys << ","
                           << std::fixed << std::setprecision(4) << t_send << ","
                           << std::fixed << std::setprecision(4) << t_timeout << ","
                           << ap.difficultyT << ","
                           << std::fixed << std::setprecision(6) << timeoutDuration << ","
                           << std::fixed << std::setprecision(6) << 0.0 << ","
                           << std::fixed << std::setprecision(6) << 0.0 << ","
                           << 0 << "," // valid = 0
                           << 1 << "," // no_response = 1
                           << 0 << "," // in_range = 0 (excluded from scoring per Guide Step 4.6 & Decision D4.2)
                           << k << ","
                           << std::fixed << std::setprecision(4) << kappa << ","
                           << devClass << ","
                           << std::fixed << std::setprecision(6) << trueSpeed << ","
                           << std::fixed << std::setprecision(6) << 1.0 << ","
                           << "," // dist_to_rsu empty when unknown (NaN in pandas)
                           << std::fixed << std::setprecision(2) << -100.0 << ","
                           << std::fixed << std::setprecision(4) << ap.Dn << ","
                           << std::fixed << std::setprecision(4) << ap.Sn << ","
                           << std::fixed << std::setprecision(4) << ap.Ln << "\n";
                }
            }
        }
    }

    activePuzzles.erase(pit);
}

void FogNode::finish()
{
    if (beaconLog.is_open()) {
        beaconLog.flush();
        beaconLog.close();
    }
    if (lqLog.is_open()) {
        lqLog.flush();
        lqLog.close();
    }
    if (vdfLog.is_open()) {
        vdfLog.flush();
        vdfLog.close();
    }
}

} // namespace vanet_c1c2
