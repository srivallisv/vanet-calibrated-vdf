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
        double tRef = default(0.0000072635);
        double sigmaL = default(0.08);
        int mCal = default(6);
        double sybilStepSigma = default(1.0);
        bool ditherEnabled = default(true);
        double ditherRange = default(0.20);
        // Step 8: data traffic and forwarding (values passed from config.yaml black_hole section)
        bool dataEnabled = default(true);
        double dataInterval @unit(s) = default(2s);
        int dataSizeBytes = default(512);
        double destChangeInterval @unit(s) = default(30s);
        double destMinDistance = default(300.0);
        double tauFw @unit(s) = default(0.3s);
        int hopCap = default(15);
        double dataStartDelay @unit(s) = default(10s);
        double neighbourFreshness @unit(s) = default(3s);
        dataUserPriority = default(1);
        string lqMode = default("time_window");
        @class(VehicleBeaconApp);
        @display("i=block/app");
}
