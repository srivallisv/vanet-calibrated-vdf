#include "FogNode.h"
#include "VehicleBeaconApp.h"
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
    , tRef(7.2635e-06)
    , recalibrationPeriod(300.0)
    , gammaP(0.3)
    , driftLimit(0.5)
    , nextPuzzleId(0)
    , rosterLoaded(false)
{
    for (int r = 0; r < 3; ++r) {
        rsuPuzzleTimers[r] = nullptr;
        lastRsuPuzzleSendTime[r] = 0.0;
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

    for (auto& pair : recalibTimers) {
        if (pair.second) {
            std::string* p = static_cast<std::string*>(pair.second->getContextPointer());
            if (p) delete p;
            cancelAndDelete(pair.second);
        }
    }
    recalibTimers.clear();

    if (beaconLog.is_open()) beaconLog.close();
    if (lqLog.is_open()) lqLog.close();
    if (vdfLog.is_open()) vdfLog.close();
    if (profilesLog.is_open()) profilesLog.close();
    if (calibDetailsLog.is_open()) calibDetailsLog.close();
}

void FogNode::initialize()
{
    logDir = par("logDir").stdstringValue();
    difficultyScale = par("difficultyScale").intValue();
    timeoutDuration = par("timeout").doubleValue();
    dMin = par("dMin").doubleValue();
    tRef = par("tRef").doubleValue();
    recalibrationPeriod = par("recalibrationPeriod").doubleValue();
    gammaP = par("gammaP").doubleValue();
    driftLimit = par("driftLimit").doubleValue();
    ditherEnabled = hasPar("ditherEnabled") ? par("ditherEnabled").boolValue() : true;
    ditherRange = hasPar("ditherRange") ? par("ditherRange").doubleValue() : 0.20;
    mCal = hasPar("mCal") ? par("mCal").intValue() : 6;
    sigmaFleet = hasPar("sigmaFleet") ? par("sigmaFleet").doubleValue() : 0.086202;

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
        vdfLog << "run_id,puzzle_id,rsu_id,identity_id,phys_id,t_send,t_recv,T,Ta,C,R,valid,no_response,in_range,busy_calibrating,k_conc,kappa,device_class,true_speed_factor,load_factor_u,dist_to_rsu,rssi_dbm,Dn,Sn,Ln\n";
    }

    // 4. profiles.csv (Specification: Guide Step 5, Decision D4)
    std::string pPath = logDir + "/profiles.csv";
    std::ifstream checkP(pPath);
    bool needPHeader = (!checkP.good() || checkP.peek() == std::ifstream::traits_type::eof());
    checkP.close();

    profilesLog.open(pPath, std::ios::out | std::ios::app);
    if (needPHeader && profilesLog.is_open()) {
        profilesLog << "phys_id,t_calibrated,a_v,r_v,sigma_v,sigma_rel,s_hat,profile_ok,profile_drift,err_v,device_class,true_speed_factor,attempt\n";
    }

    // 5. calibration_details.csv (Empirical calibration audit log)
    std::string cdPath = logDir + "/calibration_details.csv";
    std::ifstream checkCD(cdPath);
    bool needCDHeader = (!checkCD.good() || checkCD.peek() == std::ifstream::traits_type::eof());
    checkCD.close();

    calibDetailsLog.open(cdPath, std::ios::out | std::ios::app);
    if (needCDHeader && calibDetailsLog.is_open()) {
        calibDetailsLog << "phys_id,attempt,is_recalib,t_start,t_end,duration_s,n_msgs,n_bytes,profile_ok\n";
    }

    // 6. calibration_answers.csv (Empirical per-puzzle calibration answer audit log for Fix B)
    std::string caPath = logDir + "/calibration_answers.csv";
    std::ifstream checkCA(caPath);
    bool needCAHeader = (!checkCA.good() || checkCA.peek() == std::ifstream::traits_type::eof());
    checkCA.close();

    calibAnswersLog.open(caPath, std::ios::out | std::ios::app);
    if (needCAHeader && calibAnswersLog.is_open()) {
        calibAnswersLog << "phys_id,attempt,seq,t_send,t_recv,T,Ta,C,R,device_class\n";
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
            lastRsuPuzzleSendTime[r] = simTime();
            issuePuzzleForRsu(r);
            scheduleAt(simTime() + 10.0, rsuPuzzleTimers[r]);
            return;
        }
    }

    if (msg->isSelfMessage()) {
        std::string mName = msg->getName();
        if (mName == "PUZZLE_TIMEOUT") {
            int pid = msg->getKind();
            handlePuzzleTimeout(pid);
            timeoutTimers.erase(pid);
            delete msg;
            return;
        }
        if (mName == "CALIB_PUZZLE_TIMEOUT") {
            int pid = msg->getKind();
            auto pit = calibPuzzleToVeh.find(pid);
            if (pit != calibPuzzleToVeh.end()) {
                std::string phys = pit->second;
                calibPuzzleToVeh.erase(pit);
                auto sit = activeSessions.find(phys);
                if (sit != activeSessions.end()) {
                    sit->second.timeoutTimer = nullptr;
                    finishCalibrationSession(phys, false);
                }
            }
            timeoutTimers.erase(pid);
            delete msg;
            return;
        }
        if (mName == "DELAYED_RECALIB") {
            std::string* pPhys = static_cast<std::string*>(msg->getContextPointer());
            if (pPhys) {
                std::string phys = *pPhys;
                delete pPhys;
                startCalibrationSession(phys, 1, true);
            }
            delete msg;
            return;
        }
        if (mName.rfind("RECALIB_", 0) == 0) {
            std::string* pPhys = static_cast<std::string*>(msg->getContextPointer());
            if (pPhys) {
                std::string phys = *pPhys;
                delete pPhys;
                recalibTimers.erase(phys);
                if (contacts.count(phys) > 0 && (simTime() - contacts[phys].lastSeen <= 5.0)) {
                    startCalibrationSession(phys, 1, true);
                }
            }
            delete msg;
            return;
        }
    }

    // 1. Handle incoming VDF Answer Event from RSU
    VdfAnswerEventMessage* ans = dynamic_cast<VdfAnswerEventMessage*>(msg);
    if (ans != nullptr) {
        if (ans->isCalibration()) {
            int pid = ans->getPuzzleId();
            std::string phys = ans->getPhysId();
            auto sit = activeSessions.find(phys);
            if (sit != activeSessions.end() && sit->second.currentPuzzleId == pid) {
                auto& sess = sit->second;
                if (sess.timeoutTimer) {
                    timeoutTimers.erase(pid);
                    calibPuzzleToVeh.erase(pid);
                    cancelAndDelete(sess.timeoutTimer);
                    sess.timeoutTimer = nullptr;
                }

                double t_rx = simTime().dbl();
                double t_tx = ans->getSendTime().dbl();
                double Ta = t_rx - t_tx;
                int T = ans->getDifficultyT();
                double C = ans->getComputeTimeC();
                double R = Ta - C;

                if (calibAnswersLog.is_open()) {
                    calibAnswersLog << phys << ","
                                    << sess.attempt << ","
                                    << sess.currentPuzzleIndex << ","
                                    << std::fixed << std::setprecision(4) << t_tx << ","
                                    << std::fixed << std::setprecision(4) << t_rx << ","
                                    << T << ","
                                    << std::fixed << std::setprecision(6) << Ta << ","
                                    << std::fixed << std::setprecision(6) << C << ","
                                    << std::fixed << std::setprecision(6) << R << ","
                                    << ans->getDeviceClass() << "\n";
                    calibAnswersLog.flush();
                }

                sess.T_received.push_back(T);
                sess.Ta_received.push_back(Ta);
                sess.msgCount++; // vehicle -> RSU
                sess.byteCount += 96;

                sess.currentPuzzleIndex++;
                if (sess.currentPuzzleIndex < static_cast<int>(sess.T_cal_values.size())) {
                    sendNextCalibrationPuzzle(phys);
                } else {
                    finishCalibrationSession(phys, true);
                }
            }
            delete msg;
            return;
        }

        // Regular broadcast puzzle answer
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
                   << 0 << "," // busy_calibrating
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
        long senderMac = evt->getSenderMacAddress();

        // Track vehicle contact & trigger calibration under long-term certificate (Decision D4)
        auto& ci = contacts[phys];
        if (ci.firstSeenTime == 0.0) {
            ci.firstSeenTime = simTime();
        }
        ci.macAddress = senderMac;
        ci.lastRsu = rsu;
        ci.lastSeen = simTime();

        if (!ci.hasEverCalibrated && !ci.isCalibrating) {
            startCalibrationSession(phys, 1, false);
        } else if (ci.needsRetry && !ci.isCalibrating) {
            ci.needsRetry = false;
            startCalibrationSession(phys, 2, false);
        }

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

        // Write to beacons.csv with high precision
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

void FogNode::startCalibrationSession(const std::string& physId, int attempt, bool isRecalib)
{
    auto cit = contacts.find(physId);
    if (cit == contacts.end()) return;
    auto& ci = cit->second;
    if (ci.isCalibrating) return; // already in a session

    // Ensure vehicle is idle if recalibration:
    // Check if serving RSU sent a regular puzzle within the last 1.0s
    if (isRecalib) {
        simtime_t lastRegPuzzle = lastRsuPuzzleSendTime[ci.lastRsu];
        if (simTime() - lastRegPuzzle < 1.0) {
            // Delay recalibration by 1.0s to let regular puzzle finish
            cMessage* delayTimer = new cMessage("DELAYED_RECALIB");
            delayTimer->setContextPointer(new std::string(physId));
            scheduleAt(simTime() + 1.0, delayTimer);
            return;
        }
    }

    ci.isCalibrating = true;

    CalibSession sess;
    sess.physId = physId;
    sess.attempt = attempt;
    sess.isRecalibration = isRecalib;
    sess.currentPuzzleIndex = 0;
    if (mCal == 2) {
        sess.T_cal_values = {1000, 4000};
    } else if (mCal == 4) {
        sess.T_cal_values = {1000, 4000, 2000, 2000};
    } else if (mCal == 10) {
        sess.T_cal_values = {1000, 2000, 4000, 1000, 2000, 4000, 1000, 2000, 4000, 2000};
    } else {
        // Default mCal == 6
        sess.T_cal_values = {1000, 1000, 2000, 2000, 4000, 4000};
    }
    sess.timeoutTimer = nullptr;
    sess.servingRsu = ci.lastRsu;
    sess.vehicleMacAddress = ci.macAddress;
    sess.sessionStartTime = simTime();
    sess.msgCount = 0;
    sess.byteCount = 0;

    auto rit = roster.find(physId);
    if (rit != roster.end()) {
        sess.deviceClass = rit->second.deviceClass;
        sess.trueSpeedFactor = rit->second.trueSpeedFactor;
    } else {
        sess.deviceClass = "H";
        sess.trueSpeedFactor = 1.0;
    }

    activeSessions[physId] = sess;
    sendNextCalibrationPuzzle(physId);
}

void FogNode::sendNextCalibrationPuzzle(const std::string& physId)
{
    auto sit = activeSessions.find(physId);
    if (sit == activeSessions.end()) return;
    auto& sess = sit->second;

    if (sess.currentPuzzleIndex >= static_cast<int>(sess.T_cal_values.size())) {
        finishCalibrationSession(physId, true);
        return;
    }

    int pIdx = sess.currentPuzzleIndex;
    int T = sess.T_cal_values[pIdx];
    int pid = ++nextPuzzleId;
    sess.currentPuzzleId = pid;
    sess.currentPuzzleSendTime = simTime();
    calibPuzzleToVeh[pid] = physId;

    // Schedule timeout timer
    cMessage* tout = new cMessage("CALIB_PUZZLE_TIMEOUT");
    tout->setKind(pid);
    sess.timeoutTimer = tout;
    timeoutTimers[pid] = tout;
    scheduleAt(simTime() + timeoutDuration, tout);

    // Send VdfPuzzleMessage configured for calibration to serving RSU
    VdfPuzzleMessage* pmsg = new VdfPuzzleMessage("VDF_CALIB_PUZZLE");
    pmsg->setPuzzleId(pid);
    pmsg->setRsuId(sess.servingRsu);
    pmsg->setSendTime(simTime());
    pmsg->setDifficultyT(T);
    pmsg->setIsCalibration(true);
    pmsg->setCalibSeq(pIdx);
    pmsg->setVehicleMacAddress(sess.vehicleMacAddress);
    pmsg->setTargetPhysId(physId.c_str());

    sess.msgCount++; // RSU -> vehicle
    sess.byteCount += 80;

    send(pmsg, "toRsu$o", sess.servingRsu);
}

void FogNode::finishCalibrationSession(const std::string& physId, bool allAnswersReceived)
{
    auto sit = activeSessions.find(physId);
    if (sit == activeSessions.end()) return;
    CalibSession sess = sit->second; // copy
    if (sess.timeoutTimer) {
        timeoutTimers.erase(sess.currentPuzzleId);
        calibPuzzleToVeh.erase(sess.currentPuzzleId);
        cancelAndDelete(sess.timeoutTimer);
        sess.timeoutTimer = nullptr;
    }
    activeSessions.erase(physId);

    auto& ci = contacts[physId];
    ci.isCalibrating = false;

    bool validFit = false;
    double a_v = 0.0;
    double r_v = 0.0;
    double sigma_v = 0.0;
    double sigma_rel = 0.0;
    double s_hat = 0.0;
    double err_v = 0.0;
    int profile_drift = 0;

    if (allAnswersReceived && sess.Ta_received.size() == sess.T_cal_values.size()) {
        size_t mCount = sess.Ta_received.size();
        double sumT = 0.0, sumTa = 0.0;
        for (size_t i = 0; i < mCount; ++i) {
            sumT += sess.T_received[i];
            sumTa += sess.Ta_received[i];
        }
        double meanT = sumT / static_cast<double>(mCount);
        double meanTa = sumTa / static_cast<double>(mCount);

        double num = 0.0, den = 0.0;
        for (size_t i = 0; i < mCount; ++i) {
            double dt = sess.T_received[i] - meanT;
            double dta = sess.Ta_received[i] - meanTa;
            num += dt * dta;
            den += dt * dt;
        }

        if (den > 0.0) {
            a_v = num / den;
            r_v = meanTa - a_v * meanT;

            std::vector<int> keptT = sess.T_received;
            std::vector<double> keptTa = sess.Ta_received;
            size_t filteredCount = mCount;   // points surviving the MAD filter (pre-D14.2 validity rule for m_cal >= 6)

            // Robust calibration fit (Item 2): remove points with residual > 3 x MAD (only if mCount >= 4)
            if (mCount >= 4) {
                std::vector<double> resids(mCount);
                std::vector<double> sortedResids(mCount);
                for (size_t i = 0; i < mCount; ++i) {
                    resids[i] = sess.Ta_received[i] - (a_v * sess.T_received[i] + r_v);
                    sortedResids[i] = resids[i];
                }
                std::sort(sortedResids.begin(), sortedResids.end());
                double medResid = (mCount % 2 == 1)
                    ? sortedResids[mCount / 2]
                    : 0.5 * (sortedResids[mCount / 2 - 1] + sortedResids[mCount / 2]);

                std::vector<double> absDev(mCount);
                for (size_t i = 0; i < mCount; ++i) {
                    absDev[i] = std::abs(resids[i] - medResid);
                }
                std::sort(absDev.begin(), absDev.end());
                double mad = (mCount % 2 == 1)
                    ? absDev[mCount / 2]
                    : 0.5 * (absDev[mCount / 2 - 1] + absDev[mCount / 2]);
                double thresh = std::max(0.005, 3.0 * mad);

                std::vector<int> filterT;
                std::vector<double> filterTa;
                for (size_t i = 0; i < mCount; ++i) {
                    if (std::abs(resids[i] - medResid) <= thresh) {
                        filterT.push_back(sess.T_received[i]);
                        filterTa.push_back(sess.Ta_received[i]);
                    }
                }
                filteredCount = filterT.size();

                // Minimum points required after outlier rejection
                size_t minReq = (mCount >= 6) ? 4 : (mCount - 1);
                if (filterT.size() >= minReq && filterT.size() < mCount) {
                    double kSumT = 0.0, kSumTa = 0.0;
                    for (size_t i = 0; i < filterT.size(); ++i) {
                        kSumT += filterT[i];
                        kSumTa += filterTa[i];
                    }
                    double kMeanT = kSumT / filterT.size();
                    double kMeanTa = kSumTa / filterT.size();
                    double kNum = 0.0, kDen = 0.0;
                    for (size_t i = 0; i < filterT.size(); ++i) {
                        double dt = filterT[i] - kMeanT;
                        double dta = filterTa[i] - kMeanTa;
                        kNum += dt * dta;
                        kDen += dt * dt;
                    }
                    if (kDen > 0.0) {
                        a_v = kNum / kDen;
                        r_v = kMeanTa - a_v * kMeanT;
                        keptT = filterT;
                        keptTa = filterTa;
                    }
                }
            }

            size_t nPts = keptT.size();
            double ssResid = 0.0;
            double ssRelResid = 0.0;
            double finalMeanTa = 0.0;
            for (size_t i = 0; i < nPts; ++i) {
                double pred = a_v * keptT[i] + r_v;
                double e = keptTa[i] - pred;
                ssResid += e * e;
                double rel_e = e / (pred + 1e-9);
                ssRelResid += rel_e * rel_e;
                finalMeanTa += keptTa[i];
            }
            finalMeanTa /= nPts;

            if (nPts <= 2) {
                // When m_cal == 2 (or nPts <= 2), dof = nPts - 2 = 0.
                // Per D14.2: use the fleet sigma (sigmaFleet) for this case.
                // sigma_fleet is a RELATIVE spread (calibration_constants.json, E8): sigma_rel = sigma_fleet,
                // sigma_v = sigma_fleet * mean Ta (fix 2026-11-29, D14.7; the first version used it as an absolute spread).
                sigma_rel = sigmaFleet;
                sigma_v = sigmaFleet * finalMeanTa;
            } else {
                double dof = static_cast<double>(nPts - 2);
                sigma_v = std::sqrt(ssResid / dof);
                sigma_rel = std::sqrt(ssRelResid / dof);
            }

            // Safety rules: clip r_v to [0.0, 0.5 s]
            r_v = std::max(0.0, std::min(0.5, r_v));

            // Valid fit: positive slope, residual spread < 0.5 meanTa, relative residual < 0.25, at least min valid points
            // m_cal >= 6: identical to the rule used for campaigns A-D (fit invalid if fewer than 4 points survive the filter).
            // m_cal < 6 (campaign F only, D14.2): all m_cal points must be kept.
            bool enoughPts = (mCount >= 6) ? (filteredCount >= 4) : (filteredCount >= ((mCount >= 4) ? mCount - 1 : mCount));   // m_cal 4: one outlier may be dropped (same minReq as the refit)
            if (a_v > 0.0 && sigma_v < 0.5 * finalMeanTa && sigma_rel < 0.25 && enoughPts) {
                validFit = true;
            }
        }
    }

    if (validFit) {
        ci.hasEverCalibrated = true;
        calibHistory[physId].push_back({sess.sessionStartTime, simTime()});
        if (ci.firstProfileTime == 0.0) {
            ci.firstProfileTime = simTime();
        }

        if (sess.isRecalibration && profiles.count(physId) > 0 && profiles[physId].profile_ok == 1) {
            auto& oldProf = profiles[physId];
            double drift = std::abs(a_v - oldProf.a_v) / oldProf.a_v;
            if (drift > driftLimit) {
                profile_drift = 1;
                // Keep old profile until confirmed by second recalibration
                a_v = oldProf.a_v;
                r_v = oldProf.r_v;
                sigma_v = oldProf.sigma_v;
                sigma_rel = oldProf.sigma_rel;
            } else {
                profile_drift = 0;
                // Equation E11: a_v <- (1 - gamma_p)*a_v + gamma_p*a_new
                a_v = (1.0 - gammaP) * oldProf.a_v + gammaP * a_v;
                r_v = (1.0 - gammaP) * oldProf.r_v + gammaP * r_v;
                sigma_v = (1.0 - gammaP) * oldProf.sigma_v + gammaP * sigma_v;
                sigma_rel = (1.0 - gammaP) * oldProf.sigma_rel + gammaP * sigma_rel;
            }
        }

        // Equation E9 & E10
        s_hat = tRef / a_v;
        err_v = (s_hat - sess.trueSpeedFactor) / sess.trueSpeedFactor;

        VehicleProfile prof;
        prof.physId = physId;
        prof.tCalibrated = simTime().dbl();
        prof.a_v = a_v;
        prof.r_v = r_v;
        prof.sigma_v = sigma_v;
        prof.sigma_rel = sigma_rel;
        prof.s_hat = s_hat;
        prof.profile_ok = 1;
        prof.profile_drift = profile_drift;
        prof.err_v = err_v;
        prof.deviceClass = sess.deviceClass;
        prof.trueSpeedFactor = sess.trueSpeedFactor;
        prof.attempt = sess.attempt;
        prof.hasProfile = true;
        profiles[physId] = prof;

        logProfileRow(prof);
        logCalibDetails(physId, sess.attempt, sess.isRecalibration, sess.sessionStartTime, simTime(), sess.msgCount, sess.byteCount, true);

        // Schedule next recalibration at simTime() + recalibrationPeriod (300.0s)
        std::string timerName = "RECALIB_" + physId;
        cMessage* recalTimer = new cMessage(timerName.c_str());
        recalTimer->setContextPointer(new std::string(physId));
        recalibTimers[physId] = recalTimer;
        scheduleAt(simTime() + recalibrationPeriod, recalTimer);
        return;
    }

    // Attempt failed
    if (sess.attempt == 1) {
        calibHistory[physId].push_back({sess.sessionStartTime, simTime()});
        VehicleProfile failedProf;
        failedProf.physId = physId;
        failedProf.tCalibrated = simTime().dbl();
        failedProf.a_v = a_v;
        failedProf.r_v = r_v;
        failedProf.sigma_v = sigma_v;
        failedProf.sigma_rel = 0.0;
        failedProf.s_hat = 0.0;
        failedProf.profile_ok = 0;
        failedProf.profile_drift = 0;
        failedProf.err_v = 0.0;
        failedProf.deviceClass = sess.deviceClass;
        failedProf.trueSpeedFactor = sess.trueSpeedFactor;
        failedProf.attempt = 1;
        failedProf.hasProfile = false;
        logProfileRow(failedProf);
        logCalibDetails(physId, 1, sess.isRecalibration, sess.sessionStartTime, simTime(), sess.msgCount, sess.byteCount, false);

        // Retry once on next received beacon when vehicle has advanced deeper into coverage (Guide Step 5.3)
        ci.needsRetry = true;
    } else {
        // Attempt 2 failed: finalize profile_ok = 0
        ci.hasEverCalibrated = true;
        calibHistory[physId].push_back({sess.sessionStartTime, simTime()});
        VehicleProfile failedProf;
        failedProf.physId = physId;
        failedProf.tCalibrated = simTime().dbl();
        failedProf.a_v = a_v;
        failedProf.r_v = r_v;
        failedProf.sigma_v = sigma_v;
        failedProf.sigma_rel = 0.0;
        failedProf.s_hat = 0.0;
        failedProf.profile_ok = 0;
        failedProf.profile_drift = 0;
        failedProf.err_v = 0.0;
        failedProf.deviceClass = sess.deviceClass;
        failedProf.trueSpeedFactor = sess.trueSpeedFactor;
        failedProf.attempt = 2;
        failedProf.hasProfile = false;
        profiles[physId] = failedProf;
        permanentlyFailedProfiles.insert(physId);

        logProfileRow(failedProf);
        logCalibDetails(physId, 2, sess.isRecalibration, sess.sessionStartTime, simTime(), sess.msgCount, sess.byteCount, false);
    }
}

void FogNode::logProfileRow(const VehicleProfile& p)
{
    if (!profilesLog.is_open()) return;
    profilesLog << p.physId << ","
                << std::fixed << std::setprecision(4) << p.tCalibrated << ","
                << std::scientific << std::setprecision(8) << p.a_v << ","
                << std::fixed << std::setprecision(6) << p.r_v << ","
                << std::fixed << std::setprecision(6) << p.sigma_v << ","
                << std::fixed << std::setprecision(6) << p.sigma_rel << ","
                << std::fixed << std::setprecision(6) << p.s_hat << ","
                << p.profile_ok << ","
                << p.profile_drift << ","
                << std::fixed << std::setprecision(6) << p.err_v << ","
                << p.deviceClass << ","
                << std::fixed << std::setprecision(6) << p.trueSpeedFactor << ","
                << p.attempt << "\n";
    profilesLog.flush();
}

void FogNode::logCalibDetails(const std::string& physId, int attempt, bool isRecalib, simtime_t tStart, simtime_t tEnd, int nMsgs, long nBytes, bool ok)
{
    if (!calibDetailsLog.is_open()) return;
    calibDetailsLog << physId << ","
                    << attempt << ","
                    << (isRecalib ? 1 : 0) << ","
                    << std::fixed << std::setprecision(4) << tStart.dbl() << ","
                    << std::fixed << std::setprecision(4) << tEnd.dbl() << ","
                    << std::fixed << std::setprecision(4) << (tEnd.dbl() - tStart.dbl()) << ","
                    << nMsgs << ","
                    << nBytes << ","
                    << (ok ? 1 : 0) << "\n";
    calibDetailsLog.flush();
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

    // Schedule timeout at sendTime + timeoutDuration (5.0s)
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
    pmsg->setIsCalibration(false);

    send(pmsg, "toRsu$o", rsu);
}

void FogNode::handlePuzzleTimeout(int puzzleId)
{
    auto pit = activePuzzles.find(puzzleId);
    if (pit == activePuzzles.end()) return;
    const ActivePuzzle& ap = pit->second;

    int rsu = ap.rsuId;
    double t_send = ap.sendTime.dbl();
    double t_min = t_send - 1.0;
    double t_max = t_send + 1.0;

    std::map<std::string, const RsuBeaconEntry*> candidates;
    std::map<std::string, int> beaconCounts;
    for (const auto& rec : rsuBeacons[rsu]) {
        if (rec.t >= t_min && rec.t <= t_max) {
            if (ap.answeredIdentities.count(rec.identityId) == 0) {
                candidates[rec.identityId] = &rec;
                beaconCounts[rec.identityId]++;
            }
        }
    }

    for (const auto& pair : candidates) {
        const std::string& id = pair.first;
        const RsuBeaconEntry* bEntry = pair.second;
        int beaconCount = beaconCounts[id];

        // Decision D4.1: in_range = 1 if RSU heard at least one beacon within [t_send - 1.0, t_send + 1.0]
        bool inRange = (beaconCount >= 1);

        // Fix A: Check if vehicle dropped the regular puzzle because it was busy calibrating
        bool busyCalibrating = false;
        auto cit = contacts.find(bEntry->physId);
        if (cit != contacts.end()) {
            if (cit->second.firstProfileTime == 0.0 || ap.sendTime < cit->second.firstProfileTime) {
                busyCalibrating = true;
            } else {
                auto hit = calibHistory.find(bEntry->physId);
                if (hit != calibHistory.end()) {
                    for (const auto& iv : hit->second) {
                        if (ap.sendTime >= iv.start && ap.sendTime <= iv.end) {
                            busyCalibrating = true;
                            break;
                        }
                    }
                }
                auto sit = activeSessions.find(bEntry->physId);
                if (sit != activeSessions.end()) {
                    if (ap.sendTime >= sit->second.sessionStartTime) {
                        busyCalibrating = true;
                    }
                }
            }
        }

        int noResponseVal = busyCalibrating ? 0 : 1;
        int inRangeVal = busyCalibrating ? 1 : (inRange ? 1 : 0);
        int busyCalibVal = busyCalibrating ? 1 : 0;

        std::string devClass = "H";
        double speedFactor = 1.0;
        int k = 1;
        auto rit = roster.find(id);
        if (rit != roster.end()) {
            devClass = rit->second.deviceClass;
            speedFactor = rit->second.trueSpeedFactor;
            k = rit->second.k;
        }

        int c_v = 4;
        if (devClass == "M") c_v = 2;
        else if (devClass == "L") c_v = 1;
        double kappa = std::max(1.0, static_cast<double>(k) / static_cast<double>(c_v));

        int Ti = ap.difficultyT;
        if (ditherEnabled) {
            Ti = computeDitheredDifficulty(ap.difficultyT, ap.puzzleId, rsu, id, ditherRange);
        }

        if (vdfLog.is_open()) {
            vdfLog << runId << ","
                   << ap.puzzleId << ","
                   << rsu << ","
                   << id << ","
                   << bEntry->physId << ","
                   << std::fixed << std::setprecision(4) << t_send << ","
                   << std::fixed << std::setprecision(4) << (t_send + timeoutDuration) << ","
                   << Ti << ","
                   << "NaN" << "," // Ta
                   << "NaN" << "," // C
                   << "NaN" << "," // R
                   << 0 << "," // valid
                   << noResponseVal << "," // no_response (0 if busy_calibrating)
                   << inRangeVal << "," // in_range
                   << busyCalibVal << "," // busy_calibrating (Fix A)
                   << k << ","
                   << std::fixed << std::setprecision(4) << kappa << ","
                   << devClass << ","
                   << std::fixed << std::setprecision(6) << speedFactor << ","
                   << "NaN" << "," // u
                   << std::fixed << std::setprecision(2) << bEntry->distToRsu << ","
                   << "NaN" << "," // rssi
                   << std::fixed << std::setprecision(4) << ap.Dn << ","
                   << std::fixed << std::setprecision(4) << ap.Sn << ","
                   << std::fixed << std::setprecision(4) << ap.Ln << "\n";
        }
    }

    activePuzzles.erase(pit);
}

void FogNode::finish()
{
    VehicleBeaconApp::writePacketOutcomes();
    if (beaconLog.is_open()) beaconLog.close();
    if (lqLog.is_open()) lqLog.close();
    if (vdfLog.is_open()) vdfLog.close();
    if (profilesLog.is_open()) profilesLog.close();
    if (calibDetailsLog.is_open()) calibDetailsLog.close();
    if (calibAnswersLog.is_open()) calibAnswersLog.close();
}

} // namespace vanet_c1c2
