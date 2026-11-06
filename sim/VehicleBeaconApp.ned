package vanet_c1c2;

import org.car2x.veins.modules.application.ieee80211p.DemoBaseApplLayer;

simple VehicleBeaconApp extends DemoBaseApplLayer
{
    parameters:
        sendBeacons = default(false); // we control beacon scheduling directly in VehicleBeaconApp
        beaconInterval = default(1s);
        string logDir = default("logs/current");
        double v2vSnapshotPeriod @unit(s) = default(5s);
        bool logFullV2V = default(false);
        @class(VehicleBeaconApp);
        @display("i=block/app");
}
