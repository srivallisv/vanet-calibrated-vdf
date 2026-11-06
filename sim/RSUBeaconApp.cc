#include "RSUBeaconApp.h"
#include "veins/modules/phy/DeciderResult80211.h"
#include <cmath>

namespace vanet_c1c2 {

Define_Module(RSUBeaconApp);

RSUBeaconApp::RSUBeaconApp()
    : rsuId(0)
    , rsuX(500.0)
    , rsuY(250.0)
{
}

RSUBeaconApp::~RSUBeaconApp()
{
}

void RSUBeaconApp::initialize(int stage)
{
    veins::DemoBaseApplLayer::initialize(stage);
    if (stage == 0) {
        rsuId = par("rsuId").intValue();
        rsuX = par("rsuX").doubleValue();
        rsuY = par("rsuY").doubleValue();
    }
}

void RSUBeaconApp::onWSM(veins::BaseFrame1609_4* frame)
{
    cPacket* enc = frame->getEncapsulatedPacket();
    BeaconMessage* bmsg = dynamic_cast<BeaconMessage*>(enc);
    if (bmsg != nullptr) {
        // 1. Extract received power from DeciderResult
        double rssiDbm = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rssiDbm = res->getRecvPower_dBm();
        } else {
            // Analytical free-space fallback based on SUMO distance: Prx = Ptx + 20log10(lambda/(4*pi*d))
            double dx = bmsg->getClaimedX() - rsuX;
            double dy = bmsg->getClaimedY() - rsuY;
            double d = std::max(1.0, std::sqrt(dx * dx + dy * dy));
            // At 5.89 GHz, 20 mW (+13 dBm): -43.8 dBm at 1m, -20*log10(d)
            rssiDbm = 13.0 - 47.8 - 20.0 * std::log10(d);
        }

        // 2. Compute distance strictly in the SUMO frame (Defect X1)
        double distToRsu = std::sqrt(std::pow(bmsg->getClaimedX() - rsuX, 2) + std::pow(bmsg->getClaimedY() - rsuY, 2));

        // 3. Forward event to FogNode via 2 ms wired channel
        BeaconEventMessage* evt = new BeaconEventMessage("BEACON_EVENT");
        evt->setIdentityId(bmsg->getIdentityId());
        evt->setPhysId(bmsg->getPhysId());
        evt->setRsuId(rsuId);
        evt->setClaimedX(bmsg->getClaimedX());
        evt->setClaimedY(bmsg->getClaimedY());
        evt->setClaimedSpeed(bmsg->getClaimedSpeed());
        evt->setClaimedHeading(bmsg->getClaimedHeading());
        evt->setDistToRsu(distToRsu);
        evt->setRssiDbm(rssiDbm);
        evt->setPosTime(bmsg->getPosTime());
        evt->setSequenceNumber(bmsg->getSequenceNumber());
        evt->setReceptionTime(simTime());

        send(evt, "toFog$o");
    }
}

} // namespace vanet_c1c2
