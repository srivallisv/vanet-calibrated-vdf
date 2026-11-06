#pragma once

#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "BeaconMessage_m.h"
#include "BeaconEventMessage_m.h"

namespace vanet_c1c2 {

class RSUBeaconApp : public veins::DemoBaseApplLayer {
protected:
    int rsuId;
    double rsuX;
    double rsuY;

public:
    RSUBeaconApp();
    virtual ~RSUBeaconApp();
    virtual void initialize(int stage) override;

protected:
    virtual void onWSM(veins::BaseFrame1609_4* frame) override;
};

} // namespace vanet_c1c2
