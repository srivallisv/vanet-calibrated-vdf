package vanet_c1c2;

import org.car2x.veins.modules.application.ieee80211p.DemoBaseApplLayer;

simple RSUBeaconApp extends DemoBaseApplLayer
{
    parameters:
        sendBeacons = default(false);
        int rsuId = default(0);
        double rsuX = default(500.0);
        double rsuY = default(250.0);
        @class(RSUBeaconApp);
        @display("i=block/app");
    gates:
        output toFog;
}
