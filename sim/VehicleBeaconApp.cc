#include "VehicleBeaconApp.h"
#include "veins/modules/messages/BaseFrame1609_4_m.h"
#include "veins/modules/mobility/traci/TraCIConnection.h"
#include "veins/modules/phy/DeciderResult80211.h"
#include "veins/modules/utility/Consts80211p.h"
#include <iomanip>
#include <cmath>
#include <sstream>
#include <algorithm>
#include <cstring>

namespace vanet_c1c2 {

Define_Module(VehicleBeaconApp);

std::map<std::string, VehicleAttackConfig> VehicleBeaconApp::attackerConfigs;
bool VehicleBeaconApp::attackerConfigsLoaded = false;
std::ofstream VehicleBeaconApp::truePosLog;
bool VehicleBeaconApp::logInitialized = false;
std::ofstream VehicleBeaconApp::v2vLog;
bool VehicleBeaconApp::v2vLogInitialized = false;
std::ofstream VehicleBeaconApp::v2vSnapshotLog;
bool VehicleBeaconApp::v2vSnapshotLogInitialized = false;
std::string VehicleBeaconApp::activeLogDir = "";
unsigned long long VehicleBeaconApp::totalBeaconsSent = 0;
unsigned long long VehicleBeaconApp::totalV2VReceptions = 0;
std::map<std::string, VehRegistryEntry> VehicleBeaconApp::vehRegistry;
std::map<long, PacketState> VehicleBeaconApp::packetStates;
long VehicleBeaconApp::nextPacketId = 0;
std::ofstream VehicleBeaconApp::hopsLog;
std::ofstream VehicleBeaconApp::rxActionsLog;
bool VehicleBeaconApp::dataLogsInitialized = false;
bool VehicleBeaconApp::packetsWritten = false;

VehicleBeaconApp::VehicleBeaconApp()
    : beaconTimer(nullptr)
    , snapshotTimer(nullptr)
    , beaconInterval(1.0)
    , v2vSnapshotPeriod(5.0)
    , logFullV2V(false)
    , wsmSerial(0)
    , tRef(0.0000072635)
    , sigmaL(0.08)
    , mCal(6)
    , hasPosition(false)
    , lastPosTime(0.0)
    , lastSpeed(0.0)
    , lastHeading(0.0)
    , attackConfigLoaded(false)
    , isCalibrating(false)
    , isCalibrated(false)
{
}

VehicleBeaconApp::~VehicleBeaconApp()
{
    cancelAndDelete(beaconTimer);
    cancelAndDelete(snapshotTimer);
    cancelAndDelete(calibSafetyTimer);
    for (cMessage* msg : pendingDelayedBeacons) {
        if (msg) cancelAndDelete(msg);
    }
    pendingDelayedBeacons.clear();
    for (cMessage* msg : pendingDelayedAnswers) {
        if (msg) cancelAndDelete(msg);
    }
    pendingDelayedAnswers.clear();
    cancelAndDelete(dataTimer);
    dataTimer = nullptr;
    for (auto& kv : pendingObs) {
        if (kv.second.timer) cancelAndDelete(kv.second.timer);
    }
    pendingObs.clear();
    if (!physId.empty()) vehRegistry.erase(physId);
}

void VehicleBeaconApp::initialize(int stage)
{
    veins::DemoBaseApplLayer::initialize(stage);
    if (stage == 0) {
        beaconInterval = par("beaconInterval").doubleValue();
        v2vSnapshotPeriod = par("v2vSnapshotPeriod").doubleValue();
        logFullV2V = par("logFullV2V").boolValue();
        logDir = par("logDir").stdstringValue();
        tRef = par("tRef").doubleValue();
        sigmaL = par("sigmaL").doubleValue();
        mCal = par("mCal").intValue();   // calibration puzzles per session, must equal fog.mCal (D14.8)
        sigmaStep = hasPar("sybilStepSigma") ? par("sybilStepSigma").doubleValue() : 1.0;
        ditherEnabled = hasPar("ditherEnabled") ? par("ditherEnabled").boolValue() : true;
        ditherRange = hasPar("ditherRange") ? par("ditherRange").doubleValue() : 0.20;
        hasPosition = false;
        lastPosTime = 0.0;
        isCalibrating = false;
        isCalibrated = false;
        // Step 8 parameters (values passed from config.yaml black_hole section by run_simulation.py)
        dataEnabled = hasPar("dataEnabled") ? par("dataEnabled").boolValue() : true;
        dataInterval = hasPar("dataInterval") ? par("dataInterval").doubleValue() : 2.0;
        dataSizeBytes = hasPar("dataSizeBytes") ? par("dataSizeBytes").intValue() : 512;
        destChangeInterval = hasPar("destChangeInterval") ? par("destChangeInterval").doubleValue() : 30.0;
        destMinDistance = hasPar("destMinDistance") ? par("destMinDistance").doubleValue() : 300.0;
        tauFw = hasPar("tauFw") ? par("tauFw").doubleValue() : 0.3;
        hopCap = hasPar("hopCap") ? par("hopCap").intValue() : 15;
        dataStartDelay = hasPar("dataStartDelay") ? par("dataStartDelay").doubleValue() : 10.0;
        neighbourFreshness = hasPar("neighbourFreshness") ? par("neighbourFreshness").doubleValue() : 3.0;
        dataUserPriority = hasPar("dataUserPriority") ? par("dataUserPriority").intValue() : 1;
        lqMode = hasPar("lqMode") ? par("lqMode").stdstringValue() : "time_window";
    }
    else if (stage == 1) {
        initLogger();
        ensureAttackConfig();

        beaconTimer = new cMessage("beaconTimer");
        snapshotTimer = new cMessage("snapshotTimer");

        // Independent beacon timer: random offset drawn uniformly from [0, 1) s
        double initialOffset = uniform(0.0, 1.0);
        scheduleAt(simTime() + initialOffset, beaconTimer);

        // Snapshot timer: scheduled every v2vSnapshotPeriod
        scheduleAt(simTime() + v2vSnapshotPeriod, snapshotTimer);

        // Step 8: data traffic timer (first packet after a start delay, random phase)
        if (dataEnabled) {
            initDataLogs();
            dataTimer = new cMessage("dataTimer");
            scheduleAt(simTime() + dataStartDelay + uniform(0.0, dataInterval), dataTimer);
        }
    }
}

void VehicleBeaconApp::ensureAttackConfig()
{
    if (attackConfigLoaded) return;
    if (mobility != nullptr) {
        std::string extId = mobility->getExternalId();
        if (!extId.empty()) {
            physId = extId;
            auto it = attackerConfigs.find(physId);
            if (it != attackerConfigs.end()) {
                attackConfig = it->second;
                attackConfigLoaded = true;
            } else if (attackerConfigsLoaded) {
                // Attacker roster was loaded from attackers.csv, but this physId is not in it
                attackConfig.k = 1;
                attackConfig.scenario = "S0";
                attackConfig.p = 0.0;
                attackConfig.identities = {physId};
                attackConfig.deviceClass = "H";
                attackConfig.trueSpeedFactor = 1.0;
                attackConfig.cores = 4;
                attackConfigLoaded = true;
            }
        }
    }
}

void VehicleBeaconApp::initLogger()
{
    if (activeLogDir != logDir) {
        attackerConfigs.clear();
        attackerConfigsLoaded = false;
    }

    if (!attackerConfigsLoaded) {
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
                    std::string ySybilStr, yBhStr, yMalStr, sandbagStr;
                    std::getline(ss, ySybilStr, ',');
                    std::getline(ss, yBhStr, ',');
                    std::getline(ss, yMalStr, ',');
                    double sbFactor = 1.0;
                    if (std::getline(ss, sandbagStr, ',')) {
                        if (!sandbagStr.empty()) {
                            try {
                                sbFactor = std::stod(sandbagStr);
                            } catch (...) {
                                sbFactor = 1.0;
                            }
                        }
                    }

                    VehicleAttackConfig cfg;
                    cfg.k = std::stoi(kStr);
                    cfg.scenario = scen;
                    cfg.p = std::stod(pStr);
                    cfg.deviceClass = devClass.empty() ? "H" : devClass;
                    cfg.trueSpeedFactor = speedStr.empty() ? 1.0 : std::stod(speedStr);
                    cfg.sandbagFactor = sbFactor;
                    if (cfg.deviceClass == "H") cfg.cores = 4;
                    else if (cfg.deviceClass == "M") cfg.cores = 2;
                    else if (cfg.deviceClass == "L") cfg.cores = 1;
                    else cfg.cores = 4;

                    std::stringstream idSS(idList);
                    std::string singleId;
                    while (std::getline(idSS, singleId, ';')) {
                        if (!singleId.empty()) {
                            cfg.identities.push_back(singleId);
                        }
                    }
                    if (cfg.identities.empty()) {
                        cfg.identities.push_back(pid);
                    }
                    attackerConfigs[pid] = cfg;
                }
            }
            attFile.close();
        }
        attackerConfigsLoaded = true;
    }

    if (logInitialized && v2vLogInitialized && v2vSnapshotLogInitialized && activeLogDir == logDir && truePosLog.is_open() && v2vSnapshotLog.is_open()) return;

    if (truePosLog.is_open()) {
        truePosLog.flush();
        truePosLog.close();
    }
    if (v2vLog.is_open()) {
        v2vLog.flush();
        v2vLog.close();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog.flush();
        v2vSnapshotLog.close();
    }

    std::string tpPath = logDir + "/true_positions.csv";
    std::ifstream check(tpPath);
    bool needHeader = (!check.good() || check.peek() == std::ifstream::traits_type::eof());
    check.close();

    truePosLog.open(tpPath, std::ios::out | std::ios::app);
    if (needHeader && truePosLog.is_open()) {
        truePosLog << "t,pos_time,phys_id,seq_num,true_x,true_y,true_speed,true_heading\n";
        truePosLog.flush();
    }
    logInitialized = true;

    std::string snapPath = logDir + "/v2v_snapshots.csv";
    std::ifstream checkSnap(snapPath);
    bool needSnapHeader = (!checkSnap.good() || checkSnap.peek() == std::ifstream::traits_type::eof());
    checkSnap.close();

    v2vSnapshotLog.open(snapPath, std::ios::out | std::ios::app);
    if (needSnapHeader && v2vSnapshotLog.is_open()) {
        v2vSnapshotLog << "t,vehicle,neighbour,lq,rx_power_dbm,distance\n";
        v2vSnapshotLog.flush();
    }
    v2vSnapshotLogInitialized = true;

    if (logFullV2V) {
        std::string v2vPath = logDir + "/v2v_receptions.csv";
        std::ifstream checkV(v2vPath);
        bool needVHeader = (!checkV.good() || checkV.peek() == std::ifstream::traits_type::eof());
        checkV.close();

        v2vLog.open(v2vPath, std::ios::out | std::ios::app);
        if (needVHeader && v2vLog.is_open()) {
            v2vLog << "t,receiver_id,sender_id,distance,rx_power_dbm\n";
            v2vLog.flush();
        }
    }
    v2vLogInitialized = true;

    activeLogDir = logDir;
}

void VehicleBeaconApp::logTruePosition(double t, double posTime, const std::string& id, int seq, double x, double y, double speed, double heading)
{
    if (!truePosLog.is_open() || !logInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (truePosLog.is_open()) {
        truePosLog << std::fixed << std::setprecision(4)
                   << t << ","
                   << posTime << ","
                   << id << ","
                   << seq << ","
                   << x << ","
                   << y << ","
                   << speed << ","
                   << heading << "\n";
    }
}

void VehicleBeaconApp::logV2VSnapshot(double t, const std::string& vehId, const std::string& neighbourId, double lq, double rxPower, double dist)
{
    if (!v2vSnapshotLog.is_open() || !v2vSnapshotLogInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog << std::fixed << std::setprecision(4)
                       << t << ","
                       << vehId << ","
                       << neighbourId << ","
                       << lq << ","
                       << rxPower << ","
                       << dist << "\n";
    }
}

void VehicleBeaconApp::logV2VReception(double t, const std::string& rxId, const std::string& txId, double dist, double rxPower)
{
    if (!v2vLog.is_open() || !v2vLogInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (v2vLog.is_open()) {
        v2vLog << std::fixed << std::setprecision(4)
               << t << ","
               << rxId << ","
               << txId << ","
               << dist << ","
               << rxPower << "\n";
    }
}

void VehicleBeaconApp::handlePositionUpdate(cObject* obj)
{
    veins::DemoBaseApplLayer::handlePositionUpdate(obj);
    ensureAttackConfig();

    lastPosTime = simTime();
    veins::Coord omnetPos = curPosition;
    veins::TraCIScenarioManager* manager = mobility ? mobility->getManager() : nullptr;
    veins::TraCIConnection* conn = manager ? manager->getConnection() : nullptr;
    if (conn != nullptr) {
        lastSumoPos = conn->omnet2traci(omnetPos);
    } else {
        lastSumoPos.x = omnetPos.x;
        lastSumoPos.y = omnetPos.y;
    }
    try {
        lastSpeed = mobility ? mobility->getSpeed() : 0.0;
    } catch (...) {
        lastSpeed = curSpeed.length();
    }
    double heading = 0.0;
    if (conn != nullptr && mobility != nullptr) {
        try {
            heading = conn->omnet2traciHeading(mobility->getHeading());
        } catch (...) {
            heading = mobility->getHeading().getRad() * 180.0 / M_PI;
        }
    }
    while (heading < 0.0) heading += 360.0;
    while (heading >= 360.0) heading -= 360.0;
    lastHeading = heading;
    hasPosition = true;

    // Step 8: keep the location-service registry up to date (true position, SUMO frame)
    if (mobility != nullptr) {
        physId = mobility->getExternalId();
        if (!physId.empty()) {
            VehRegistryEntry& e = vehRegistry[physId];
            e.x = lastSumoPos.x;
            e.y = lastSumoPos.y;
            if (attackConfigLoaded && !attackConfig.identities.empty()) e.primaryIdentity = attackConfig.identities[0];
        }
    }
}

void VehicleBeaconApp::handleSelfMsg(cMessage* msg)
{
    if (msg == beaconTimer) {
        if (hasPosition && mobility != nullptr) {
            sendBeacon();
        }
        // Independent beacon timer: 1s + small random jitter (uniform 0 to 5 ms)
        double jitter = uniform(0.0, 0.005);
        scheduleAt(simTime() + beaconInterval + jitter, beaconTimer);
        return;
    }
    else if (msg == calibSafetyTimer) {
        isCalibrating = false;
        return;
    }
    else if (msg == dataTimer) {
        if (hasPosition && mobility != nullptr) {
            generateDataPacket();
        }
        scheduleAt(simTime() + dataInterval, dataTimer);
        return;
    }
    else if (strcmp(msg->getName(), "FW_OBS") == 0) {
        // Overhearing timeout: the next hop was not heard forwarding within tau_fw
        for (auto it = pendingObs.begin(); it != pendingObs.end(); ++it) {
            if (it->second.timer == msg) {
                logHop(it->second, 0, 0, -1.0);
                delete msg;
                pendingObs.erase(it);
                return;
            }
        }
        delete msg;
        return;
    }
    else if (msg == snapshotTimer) {
        writeV2VSnapshots();
        scheduleAt(simTime() + v2vSnapshotPeriod, snapshotTimer);
        return;
    }
    else if (VdfAnswerMessage* ans = dynamic_cast<VdfAnswerMessage*>(msg)) {
        auto it = std::find(pendingDelayedAnswers.begin(), pendingDelayedAnswers.end(), msg);
        if (it != pendingDelayedAnswers.end()) {
            pendingDelayedAnswers.erase(it);
        }
        int rsu = ans->getRsuId();
        transmitVdfAnswer(ans);

        // Check if there are any remaining pending delayed answers for this RSU
        bool hasMoreForRsu = false;
        for (auto* m : pendingDelayedAnswers) {
            if (VdfAnswerMessage* other = dynamic_cast<VdfAnswerMessage*>(m)) {
                if (other->getRsuId() == rsu) {
                    hasMoreForRsu = true;
                    break;
                }
            }
        }
        if (!hasMoreForRsu) {
            activeRsuPuzzles.erase(rsu);
        }
        return;
    }
    else {
        BeaconMessage* delayedMsg = dynamic_cast<BeaconMessage*>(msg);
        if (delayedMsg != nullptr) {
            auto it = std::find(pendingDelayedBeacons.begin(), pendingDelayedBeacons.end(), msg);
            if (it != pendingDelayedBeacons.end()) {
                pendingDelayedBeacons.erase(it);
            }

            transmitBeacon(
                delayedMsg->getIdentityId(),
                delayedMsg->getClaimedX(),
                delayedMsg->getClaimedY(),
                delayedMsg->getClaimedSpeed(),
                delayedMsg->getClaimedHeading(),
                delayedMsg->getPosTime()
            );
            delete delayedMsg;
            return;
        }
    }

    veins::DemoBaseApplLayer::handleSelfMsg(msg);
}

void VehicleBeaconApp::sendBeacon()
{
    if (mobility == nullptr || !hasPosition) return;
    ensureAttackConfig();
    physId = mobility->getExternalId();

    int k = attackConfig.k;
    bool isSybil = (k >= 2 && (attackConfig.scenario == "S1" || attackConfig.scenario == "S3"));

    for (int j = 0; j < k; ++j) {
        std::string identityId = (j < static_cast<int>(attackConfig.identities.size()))
                                 ? attackConfig.identities[j]
                                 : (physId + "_" + std::to_string(j));

        double claimedX = lastSumoPos.x;
        double claimedY = lastSumoPos.y;
        double claimedSpeed = lastSpeed;
        double claimedHeading = lastHeading;

        if (isSybil) {
            if (j == 0) {
                // Identity j = 1 uses the vehicle's true position, speed, and heading
                claimedX = lastSumoPos.x;
                claimedY = lastSumoPos.y;
                claimedSpeed = lastSpeed;
                claimedHeading = lastHeading;
            } else {
                // Identity j >= 2 (0-indexed j >= 1)
                SybilOffsetState& off = sybilOffsets[j];
                if (!off.initialized) {
                    // Initial offset drawn uniformly inside a 30 m circle around attacker's true position
                    double angle = uniform(0.0, 2.0 * M_PI);
                    double radius = 30.0 * std::sqrt(uniform(0.0, 1.0));
                    off.dx = radius * std::cos(angle);
                    off.dy = radius * std::sin(angle);
                    off.initialized = true;
                } else {
                    // Offset changes by a small random step N(0, sigma_step^2) per axis
                    off.dx += normal(0.0, sigmaStep);
                    off.dy += normal(0.0, sigmaStep);
                    // Reflected so that the offset always stays within 30 m
                    double r = std::hypot(off.dx, off.dy);
                    if (r > 30.0) {
                        double rReflected = 60.0 - r; // 2 * 30.0 - r
                        if (rReflected < 0.0) rReflected = 0.0;
                        off.dx *= (rReflected / r);
                        off.dy *= (rReflected / r);
                    }
                }
                claimedX += off.dx;
                claimedY += off.dy;

                // Speed noise: zero-mean Gaussian with std 2.0 m/s, clipped at >= 0
                double sNoise = normal(0.0, 2.0);
                claimedSpeed = std::max(0.0, claimedSpeed + sNoise);

                // Claimed heading = true heading (no noise)
                claimedHeading = lastHeading;
            }
        }

        if (j == 0) {
            transmitBeacon(identityId, claimedX, claimedY, claimedSpeed, claimedHeading, lastPosTime.dbl());
        } else {
            // Sybil extra delay: U[0, 0.2 s] * (j), drawn again at every beacon (j is 0-indexed so j == identity_index - 1)
            double delay = uniform(0.0, 0.2) * j;
            BeaconMessage* delayedMsg = new BeaconMessage("DELAYED_BEACON");
            delayedMsg->setIdentityId(identityId.c_str());
            delayedMsg->setClaimedX(claimedX);
            delayedMsg->setClaimedY(claimedY);
            delayedMsg->setClaimedSpeed(claimedSpeed);
            delayedMsg->setClaimedHeading(claimedHeading);
            delayedMsg->setPosTime(lastPosTime.dbl());

            pendingDelayedBeacons.push_back(delayedMsg);
            scheduleAt(simTime() + delay, delayedMsg);
        }
    }
}

void VehicleBeaconApp::transmitBeacon(const std::string& identityId, double x, double y, double speed, double heading, double posTime)
{
    BeaconMessage* bmsg = new BeaconMessage("VANET_BEACON");
    bmsg->setIdentityId(identityId.c_str());
    bmsg->setPhysId(physId.c_str());
    bmsg->setClaimedX(x);
    bmsg->setClaimedY(y);
    bmsg->setClaimedSpeed(speed);
    bmsg->setClaimedHeading(heading);
    bmsg->setPosTime(posTime);
    bmsg->setBeaconTime(simTime());
    int curSeq = identitySeqNum[identityId]++;
    bmsg->setSequenceNumber(curSeq);
    bmsg->setSenderMacAddress(myId);

    veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("BEACON_FRAME");
    frame->encapsulate(bmsg);
    populateWSM(frame, veins::LAddress::L2BROADCAST(), wsmSerial++);
    frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
    sendDown(frame);

    totalBeaconsSent++;
    logTruePosition(simTime().dbl(), posTime, physId, curSeq, lastSumoPos.x, lastSumoPos.y, lastSpeed, lastHeading);
}

void VehicleBeaconApp::solveVdfPuzzle(VdfPuzzleMessage* pmsg)
{
    ensureAttackConfig();
    int k = attackConfig.identities.size();
    if (k < 1) k = 1;
    int k_conc = k;
    int c_v = attackConfig.cores;
    if (c_v < 1) c_v = 1;
    double kappa = std::max(1.0, static_cast<double>(k_conc) / static_cast<double>(c_v));
    double s_v = attackConfig.trueSpeedFactor;
    if (s_v <= 0.0) s_v = 1.0;
    int baseT = pmsg->getDifficultyT();
    int puzzleId = pmsg->getPuzzleId();
    int rsuId = pmsg->getRsuId();

    for (int j = 0; j < k; ++j) {
        std::string identityId = (j < static_cast<int>(attackConfig.identities.size()))
                                 ? attackConfig.identities[j]
                                 : (physId + "_" + std::to_string(j));

        int Ti = baseT;
        if (ditherEnabled) {
            Ti = computeDitheredDifficulty(baseT, puzzleId, rsuId, identityId, ditherRange);
        }

        // Equation E4: u_i = exp(Z_i), Z_i ~ Normal(0, sigmaL^2)
        double Z = normal(0.0, sigmaL);
        double u = std::exp(Z);

        // Equation E6: C_i = kappa * u * (t_ref / s_v) * Ti
        double C = kappa * u * (tRef / s_v) * static_cast<double>(Ti);

        VdfAnswerMessage* ans = new VdfAnswerMessage("VDF_ANSWER");
        ans->setPuzzleId(puzzleId);
        ans->setRsuId(rsuId);
        ans->setRsuMacAddress(pmsg->getRsuMacAddress());
        ans->setIdentityId(identityId.c_str());
        ans->setPhysId(physId.c_str());
        ans->setSendTime(pmsg->getSendTime());
        ans->setDifficultyT(Ti);
        ans->setComputeTimeC(C);
        ans->setKConc(k_conc);
        ans->setKappa(kappa);
        ans->setLoadFactorU(u);
        ans->setDeviceClass(attackConfig.deviceClass.c_str());
        ans->setTrueSpeedFactor(s_v);
        ans->setClaimedX(lastSumoPos.x);
        ans->setClaimedY(lastSumoPos.y);
        ans->setPosTime(lastPosTime.dbl());

        pendingDelayedAnswers.push_back(ans);
        scheduleAt(simTime() + C, ans);
    }
}

void VehicleBeaconApp::solveVdfCalibPuzzle(VdfPuzzleMessage* pmsg)
{
    ensureAttackConfig();
    isCalibrating = true;
    if (!calibSafetyTimer) {
        calibSafetyTimer = new cMessage("CALIB_SAFETY_TIMER");
    } else {
        cancelEvent(calibSafetyTimer);
    }
    scheduleAt(simTime() + 3.0, calibSafetyTimer);

    // Calibration puzzle solved alone: k_conc = 1, kappa = 1.0
    double s_v = attackConfig.trueSpeedFactor;
    if (s_v <= 0.0) s_v = 1.0;
    int T = pmsg->getDifficultyT();

    // Equation E4: u_i = exp(Z_i), Z_i ~ Normal(0, sigmaL^2)
    double Z = normal(0.0, sigmaL);
    double u = std::exp(Z);

    // Equation E6: C = 1.0 * u * (t_ref / s_v) * T (with sandbag slowdown factor during calibration if attacker)
    double sb = attackConfig.sandbagFactor > 0.0 ? attackConfig.sandbagFactor : 1.0;
    double C = 1.0 * u * (tRef / s_v) * static_cast<double>(T) * sb;

    VdfAnswerMessage* ans = new VdfAnswerMessage("VDF_CALIB_ANSWER");
    ans->setPuzzleId(pmsg->getPuzzleId());
    ans->setRsuId(pmsg->getRsuId());
    ans->setRsuMacAddress(pmsg->getRsuMacAddress());
    ans->setIdentityId(physId.c_str());
    ans->setPhysId(physId.c_str());
    ans->setSendTime(pmsg->getSendTime());
    ans->setDifficultyT(T);
    ans->setComputeTimeC(C);
    ans->setKConc(1);
    ans->setKappa(1.0);
    ans->setLoadFactorU(u);
    ans->setDeviceClass(attackConfig.deviceClass.c_str());
    ans->setTrueSpeedFactor(s_v);
    ans->setClaimedX(lastSumoPos.x);
    ans->setClaimedY(lastSumoPos.y);
    ans->setPosTime(lastPosTime.dbl());
    ans->setIsCalibration(true);
    ans->setCalibSeq(pmsg->getCalibSeq());

    pendingDelayedAnswers.push_back(ans);
    scheduleAt(simTime() + C, ans);
}

void VehicleBeaconApp::transmitVdfAnswer(VdfAnswerMessage* ans)
{
    veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("VDF_ANSWER_FRAME");
    frame->encapsulate(ans);
    // Unicast to RSU MAC address with ACKs enabled (rcvId = rsuMacAddress)
    populateWSM(frame, ans->getRsuMacAddress(), wsmSerial++);
    frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
    // Fix B: use identical Access Category AC_BE (UserPriority = 3) for calibration answers and regular answers
    frame->setUserPriority(3);
    sendDown(frame);

    if (ans->isCalibration() && ans->getCalibSeq() == mCal - 1) {
        // Finished all m_cal calibration puzzles of this session (was hard-coded to 6 before D14.8)
        isCalibrating = false;
        isCalibrated = true;
        if (calibSafetyTimer) {
            cancelEvent(calibSafetyTimer);
        }
    }
}

void VehicleBeaconApp::onWSM(veins::BaseFrame1609_4* frame)
{
    cPacket* enc = frame->getEncapsulatedPacket();

    // 0. Step 8: data packet (forwarding, overhearing, dropping)
    if (DataPacket* dpkt = dynamic_cast<DataPacket*>(enc)) {
        if (mobility != nullptr && hasPosition) handleDataPacket(dpkt);
        return;
    }

    // 1. Check for incoming VDF Puzzle Broadcast or Calibration from RSU
    VdfPuzzleMessage* pmsg = dynamic_cast<VdfPuzzleMessage*>(enc);
    if (pmsg != nullptr && mobility != nullptr && hasPosition) {
        physId = mobility->getExternalId();
        if (pmsg->isCalibration()) {
            if (pmsg->getTargetPhysId() == physId) {
                isCalibrating = true;
                solveVdfCalibPuzzle(pmsg);
            }
            return;
        }

        // Regular broadcast puzzle: pseudonyms cannot participate until calibrated,
        // and cannot participate while currently solving a calibration puzzle
        if (!isCalibrated || isCalibrating) {
            return;
        }

        int rsu = pmsg->getRsuId();
        int pid = pmsg->getPuzzleId();
        if (solvedPuzzles.count(pid) == 0) {
            // At most one active puzzle per RSU at a time (Decision D4.6)
            auto it = activeRsuPuzzles.find(rsu);
            if (it == activeRsuPuzzles.end()) {
                activeRsuPuzzles[rsu] = pid;
                solvedPuzzles.insert(pid);
                solveVdfPuzzle(pmsg);
            }
        }
        return;
    }

    // 2. Check for incoming V2V Beacon
    BeaconMessage* bmsg = dynamic_cast<BeaconMessage*>(enc);
    if (bmsg != nullptr && mobility != nullptr) {
        std::string senderId = bmsg->getIdentityId();
        physId = mobility->getExternalId();
        if (senderId == physId) return;

        totalV2VReceptions++;

        double t = simTime().dbl();
        double senderX = bmsg->getClaimedX();
        double senderY = bmsg->getClaimedY();
        int bSeq = bmsg->getSequenceNumber();

        double dx = senderX - lastSumoPos.x;
        double dy = senderY - lastSumoPos.y;
        double dist = std::sqrt(dx * dx + dy * dy);

        double rxPower = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rxPower = res->getRecvPower_dBm();
        }

        // Update in-memory neighbour record
        NeighbourRecord& rec = neighbourTable[senderId];
        if (rec.firstSeenTime == 0.0 || (rec.lastSeenTime > 0.0 && (simTime() - rec.lastSeenTime).dbl() > 10.0)) {
            rec.firstSeenTime = simTime();
            rec.rxTimestamps.clear();
        }
        rec.rxTimestamps.push_back(simTime());
        while (!rec.rxTimestamps.empty() && rec.rxTimestamps.front() < simTime() - 15.0) {
            rec.rxTimestamps.pop_front();
        }

        if (rec.lastSeqNum >= 0 && bSeq > rec.lastSeqNum) {
            int missed = bSeq - rec.lastSeqNum - 1;
            if (missed > 10) missed = 10;
            for (int i = 0; i < missed; ++i) {
                rec.recentBeacons.push_back(false);
                if (rec.recentBeacons.size() > 10) rec.recentBeacons.pop_front();
            }
        }
        rec.recentBeacons.push_back(true);
        if (rec.recentBeacons.size() > 10) rec.recentBeacons.pop_front();
        rec.lastSeqNum = bSeq;
        rec.lastRxPower = rxPower;
        rec.lastDist = dist;
        rec.lastSeenTime = simTime();
        rec.lastX = senderX;
        rec.lastY = senderY;

        if (logFullV2V) {
            logV2VReception(t, physId, senderId, dist, rxPower);
        }
        return;
    }
}

void VehicleBeaconApp::writeV2VSnapshots()
{
    if (mobility == nullptr) return;
    physId = mobility->getExternalId();
    double t = simTime().dbl();

    for (auto it = neighbourTable.begin(); it != neighbourTable.end(); ) {
        // Prune stale neighbours not heard from in 30 seconds
        if (simTime() - it->second.lastSeenTime > 30.0) {
            it = neighbourTable.erase(it);
            continue;
        }

        const auto& rec = it->second;
        double lq = neighbourLq(it->first);

        logV2VSnapshot(t, physId, it->first, lq, rec.lastRxPower, rec.lastDist);
        ++it;
    }
}

void VehicleBeaconApp::finish()
{
    veins::DemoBaseApplLayer::finish();
    if (getSimulation()->getSimulationStage() == omnetpp::CTX_FINISH) {
        writePacketOutcomes();
    }
    if (hopsLog.is_open()) hopsLog.flush();
    if (rxActionsLog.is_open()) rxActionsLog.flush();
    if (truePosLog.is_open()) {
        truePosLog.flush();
    }
    if (v2vLog.is_open()) {
        v2vLog.flush();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog.flush();
    }

    recordScalar("totalBeaconsSent", totalBeaconsSent);
    recordScalar("totalV2VReceptions", totalV2VReceptions);
    double avgReceivers = totalBeaconsSent > 0 ? (static_cast<double>(totalV2VReceptions) / totalBeaconsSent) : 0.0;
    recordScalar("avgReceiversPerBeacon", avgReceivers);

    if (getSimulation()->getSimulationStage() == omnetpp::CTX_FINISH) {
        std::string sumPath = (activeLogDir.empty() ? logDir : activeLogDir) + "/v2v_summary.txt";
        std::ofstream sumFile(sumPath);
        if (sumFile.is_open()) {
            sumFile << "total_beacons_sent=" << totalBeaconsSent << "\n"
                    << "total_v2v_receptions=" << totalV2VReceptions << "\n"
                    << "avg_receivers_per_beacon=" << std::fixed << std::setprecision(4) << avgReceivers << "\n";
            sumFile.close();
        }
    }
}

// ============================================================================
// Step 8: data traffic, greedy geographic forwarding, black-hole dropping and
// passive overhearing (Guide Step 8). Observations go to hops.csv (no ground
// truth); what really happened at each receiver goes to rx_actions.csv
// (ground truth only); final packet outcomes go to packets.csv.
// ============================================================================

void VehicleBeaconApp::initDataLogs()
{
    if (dataLogsInitialized && hopsLog.is_open() && rxActionsLog.is_open()) return;
    if (hopsLog.is_open()) hopsLog.close();
    if (rxActionsLog.is_open()) rxActionsLog.close();
    activeLogDir = logDir;
    hopsLog.open(activeLogDir + "/hops.csv", std::ios::out | std::ios::trunc);
    hopsLog << "packet_id,t_send,sender_identity,sender_phys,next_hop_identity,lq,forwarded,is_dest,hop_index,hop_delay_s,t_observed\n";
    rxActionsLog.open(activeLogDir + "/rx_actions.csv", std::ios::out | std::ios::trunc);
    rxActionsLog << "packet_id,t,receiver_phys,receiver_identity,action,scenario,p_drop,hop_count\n";
    dataLogsInitialized = true;
    packetsWritten = false;
    packetStates.clear();
    nextPacketId = 0;
}

bool VehicleBeaconApp::ownsIdentity(const std::string& id) const
{
    if (id == physId) return true;
    for (const auto& x : attackConfig.identities) if (x == id) return true;
    return false;
}

double VehicleBeaconApp::neighbourLq(const std::string& id) const
{
    auto it = neighbourTable.find(id);
    if (it == neighbourTable.end()) return 0.0;
    const auto& rec = it->second;

    if (lqMode == "seqgap") {
        if (rec.recentBeacons.empty()) return 0.0;
        int rx = 0;
        for (bool b : rec.recentBeacons) if (b) rx++;
        return static_cast<double>(rx) / rec.recentBeacons.size();
    }

    // time_window mode (Decision D8.6)
    simtime_t now = simTime();
    simtime_t windowStart = now - 10.0;
    int received = 0;
    for (const auto& t : rec.rxTimestamps) {
        if (t >= windowStart) received++;
    }

    double timeSpan = std::min(10.0, (now - rec.firstSeenTime).dbl());
    if (timeSpan < 0.0) timeSpan = 0.0;
    int expected = static_cast<int>(std::floor(timeSpan / beaconInterval));

    // Require at least 3 expected beacons before getting a non-zero LQ
    if (expected < 3) return 0.0;

    double lq = static_cast<double>(received) / static_cast<double>(expected);
    if (lq > 1.0) lq = 1.0;
    if (lq < 0.0) lq = 0.0;
    return lq;
}

void VehicleBeaconApp::logHop(const PendingObservation& o, int forwarded, int isDest, double tObserved)
{
    if (!hopsLog.is_open()) return;
    hopsLog << std::fixed << std::setprecision(4)
            << o.packetId << "," << o.tSent << "," << o.senderIdentity << "," << physId << ","
            << o.nextHop << "," << o.lq << ",";
    if (isDest) hopsLog << ",1,";               // destination keeps the packet: forwarded undefined
    else hopsLog << forwarded << ",0,";
    hopsLog << o.hopIndex << ",";
    if (forwarded == 1 && tObserved >= 0.0) hopsLog << (tObserved - o.tSent);
    hopsLog << ",";
    if (tObserved >= 0.0) hopsLog << tObserved;
    hopsLog << "\n";
}

void VehicleBeaconApp::generateDataPacket()
{
    ensureAttackConfig();
    if (!attackConfigLoaded || attackConfig.identities.empty()) return;
    physId = mobility->getExternalId();
    double now = simTime().dbl();

    // Choose (or keep) a destination vehicle more than destMinDistance away; change every destChangeInterval
    auto dIt = vehRegistry.find(currentDstPhys);
    bool needNew = currentDstPhys.empty() || dIt == vehRegistry.end() || (now - dstChosenTime) >= destChangeInterval;
    if (!needNew) {
        double d = std::hypot(dIt->second.x - lastSumoPos.x, dIt->second.y - lastSumoPos.y);
        if (d <= destMinDistance) needNew = true;
    }
    if (needNew) {
        std::vector<std::string> cands;
        for (const auto& kv : vehRegistry) {
            if (kv.first == physId || kv.second.primaryIdentity.empty()) continue;
            if (std::hypot(kv.second.x - lastSumoPos.x, kv.second.y - lastSumoPos.y) > destMinDistance) cands.push_back(kv.first);
        }
        if (cands.empty()) { currentDstPhys.clear(); return; }
        currentDstPhys = cands[intuniform(0, static_cast<int>(cands.size()) - 1)];
        dstChosenTime = now;
        dIt = vehRegistry.find(currentDstPhys);
    }

    long pid = ++nextPacketId;
    DataPacket* pkt = new DataPacket("DATA");
    pkt->setByteLength(dataSizeBytes);
    pkt->setPacketId(pid);
    pkt->setSrcIdentity(attackConfig.identities[0].c_str());
    pkt->setDstIdentity(dIt->second.primaryIdentity.c_str());
    pkt->setDstX(dIt->second.x);
    pkt->setDstY(dIt->second.y);
    pkt->setCreateTime(simTime());
    pkt->setHopCount(0);

    PacketState& st = packetStates[pid];
    st.srcIdentity = attackConfig.identities[0];
    st.srcPhys = physId;
    st.dstIdentity = dIt->second.primaryIdentity;
    st.dstPhys = currentDstPhys;
    st.tCreate = now;

    forwardPacket(pkt, attackConfig.identities[0]);
}

void VehicleBeaconApp::forwardPacket(DataPacket* pkt, const std::string& holderIdentity)
{
    long pid = pkt->getPacketId();
    PacketState& st = packetStates[pid];
    st.lastHolderIdentity = holderIdentity;
    double now = simTime().dbl();

    if (pkt->getHopCount() >= hopCap) {
        st.outcome = "hop_cap"; st.hops = pkt->getHopCount(); st.tEnd = now;
        delete pkt;
        return;
    }

    // Geographic forwarding on CLAIMED neighbour positions (what a real router sees).
    double myDist = std::hypot(lastSumoPos.x - pkt->getDstX(), lastSumoPos.y - pkt->getDstY());
    std::string best;
    std::string dst = pkt->getDstIdentity();

    if (lqMode == "seqgap") {
        double bestDist = myDist;
        for (const auto& kv : neighbourTable) {
            if (ownsIdentity(kv.first)) continue;
            if ((simTime() - kv.second.lastSeenTime).dbl() > neighbourFreshness) continue;
            if (kv.first == dst) { best = kv.first; bestDist = -1.0; break; }   // destination is a neighbour
            double d = std::hypot(kv.second.lastX - pkt->getDstX(), kv.second.lastY - pkt->getDstY());
            if (d < bestDist) { bestDist = d; best = kv.first; }
        }
    } else {
        // time_window mode (Decision D8.6): choose fresh neighbour maximizing progress * LQ among progress > 0
        double bestScore = 0.0;
        for (const auto& kv : neighbourTable) {
            if (ownsIdentity(kv.first)) continue;
            if ((simTime() - kv.second.lastSeenTime).dbl() > neighbourFreshness) continue;
            if (kv.first == dst) { best = kv.first; break; }   // destination is a neighbour
            double d = std::hypot(kv.second.lastX - pkt->getDstX(), kv.second.lastY - pkt->getDstY());
            double progress = myDist - d;
            if (progress <= 0.0) continue;
            double lq = neighbourLq(kv.first);
            double score = progress * lq;
            if (score > bestScore) {
                bestScore = score;
                best = kv.first;
            }
        }
    }
    if (best.empty()) {
        st.outcome = "no_route"; st.hops = pkt->getHopCount(); st.tEnd = now;
        delete pkt;
        return;
    }

    pkt->setHopCount(pkt->getHopCount() + 1);
    pkt->setSenderIdentity(holderIdentity.c_str());
    pkt->setNextHopIdentity(best.c_str());
    st.awaitingRx = true;
    st.lastTxTime = now;
    st.hops = pkt->getHopCount();

    PendingObservation o;
    o.packetId = pid;
    o.senderIdentity = holderIdentity;
    o.nextHop = best;
    o.tSent = now;
    o.lq = neighbourLq(best);
    o.hopIndex = pkt->getHopCount();
    if (best == dst) {
        logHop(o, 0, 1, -1.0);     // hops to the destination are not used by the monitor
    } else {
        auto old = pendingObs.find(pid);
        if (old != pendingObs.end() && old->second.timer) cancelAndDelete(old->second.timer);
        o.timer = new cMessage("FW_OBS");
        pendingObs[pid] = o;
        scheduleAt(simTime() + tauFw, o.timer);
    }

    veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("DATA_FRAME");
    frame->encapsulate(pkt);
    populateWSM(frame, veins::LAddress::L2BROADCAST(), wsmSerial++);
    frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
    frame->setUserPriority(dataUserPriority);
    sendDown(frame);
}

void VehicleBeaconApp::handleDataPacket(DataPacket* pkt)
{
    ensureAttackConfig();
    physId = mobility->getExternalId();
    long pid = pkt->getPacketId();
    double now = simTime().dbl();

    // (a) Passive overhearing: did my designated next hop forward this packet?
    auto po = pendingObs.find(pid);
    if (po != pendingObs.end() && po->second.nextHop == pkt->getSenderIdentity()) {
        PendingObservation o = po->second;
        if (o.timer) cancelAndDelete(o.timer);
        pendingObs.erase(po);
        logHop(o, 1, 0, now);
    }

    // (b) Am I the designated next hop?
    std::string nh = pkt->getNextHopIdentity();
    if (!ownsIdentity(nh)) return;
    PacketState& st = packetStates[pid];
    st.awaitingRx = false;

    auto logRx = [&](const char* action) {
        if (rxActionsLog.is_open())
            rxActionsLog << std::fixed << std::setprecision(4) << pid << "," << now << "," << physId << "," << nh << ","
                         << action << "," << attackConfig.scenario << "," << attackConfig.p << "," << pkt->getHopCount() << "\n";
    };

    if (ownsIdentity(pkt->getDstIdentity())) {
        logRx("deliver");
        st.outcome = "delivered"; st.hops = pkt->getHopCount(); st.tEnd = now;
        return;
    }
    bool dropper = (attackConfig.scenario == "S2" || attackConfig.scenario == "S3") && attackConfig.p > 0.0;
    if (dropper && uniform(0.0, 1.0) < attackConfig.p) {
        logRx("drop");
        st.outcome = "dropped_intentional"; st.hops = pkt->getHopCount(); st.tEnd = now;
        st.dropperPhys = physId; st.dropperIdentity = nh;
        return;
    }
    logRx("forward");
    forwardPacket(pkt->dup(), nh);
}

void VehicleBeaconApp::writePacketOutcomes()
{
    if (packetsWritten || !dataLogsInitialized) return;
    packetsWritten = true;
    double tEndSim = cSimulation::getActiveSimulation() ? cSimulation::getActiveSimulation()->getSimTime().dbl() : 0.0;
    std::string outDir = activeLogDir;
    if (outDir.empty()) outDir = ".";
    std::ofstream f(outDir + "/packets.csv", std::ios::out | std::ios::trunc);
    f << "packet_id,src_identity,src_phys,dst_identity,dst_phys,t_create,outcome,hops,t_end,dropper_phys,dropper_identity,last_holder_identity\n";
    for (auto& kv : packetStates) {
        PacketState& s = kv.second;
        std::string out = s.outcome;
        if (out.empty()) {
            // Not terminal: the last transmission never reached its next hop (channel loss),
            // unless it was sent too close to the end of the run.
            out = (tEndSim - s.lastTxTime > 1.0) ? "lost_channel" : "in_flight";
        }
        f << std::fixed << std::setprecision(4) << kv.first << "," << s.srcIdentity << "," << s.srcPhys << ","
          << s.dstIdentity << "," << s.dstPhys << "," << s.tCreate << "," << out << "," << s.hops << ",";
        if (s.tEnd >= 0.0) f << s.tEnd;
        f << "," << s.dropperPhys << "," << s.dropperIdentity << "," << s.lastHolderIdentity << "\n";
    }
    f.close();

    if (hopsLog.is_open()) {
        hopsLog.flush();
        hopsLog.close();
    }
    if (rxActionsLog.is_open()) {
        rxActionsLog.flush();
        rxActionsLog.close();
    }
}

} // namespace vanet_c1c2
