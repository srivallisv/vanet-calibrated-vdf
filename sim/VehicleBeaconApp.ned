package vanet_c1c2;

import org.car2x.veins.modules.application.ieee80211p.DemoBaseApplLayer;

simple VehicleBeaconApp extends DemoBaseApplLayer
{
    parameters:
        sendBeacons = default(false); // we control beacon scheduling directly in VehicleBeaconApp
        string logDir = default("logs/current");
        @class(VehicleBeaconApp);
        @display("i=block/app");
}
