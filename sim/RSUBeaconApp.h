#pragma once

#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "BeaconMessage_m.h"
#include "BeaconEventMessage_m.h"
#include "VdfPuzzleMessage_m.h"
#include "VdfAnswerMessage_m.h"
#include "VdfAnswerEventMessage_m.h"

namespace vanet_c1c2 {

class RSUBeaconApp : public veins::DemoBaseApplLayer {
protected:
    int rsuId;
    double rsuX;
    double rsuY;
    int rsuSeq;
    std::vector<cMessage*> pendingRepeatPuzzles;

public:
    RSUBeaconApp();
    virtual ~RSUBeaconApp();
    virtual void initialize(int stage) override;
    virtual void handleMessage(cMessage* msg) override;

protected:
    virtual void onWSM(veins::BaseFrame1609_4* frame) override;
    virtual void handleFogPuzzle(VdfPuzzleMessage* pmsg);
    virtual void handleFogCalibPuzzle(VdfPuzzleMessage* pmsg);
    virtual void handleSelfMsg(cMessage* msg) override;
};

} // namespace vanet_c1c2
