package vanet_c1c2;

simple FogNode
{
    parameters:
        string logDir = default("logs/current");
        int difficultyScale = default(10);
        double timeout @unit(s) = default(5.0s);
        double dMin = default(1.0);
        double tRef = default(7.2635e-06);
        double recalibrationPeriod @unit(s) = default(300.0s);
        double gammaP = default(0.3);
        double driftLimit = default(0.5);
        bool ditherEnabled = default(true);
        double ditherRange = default(0.20);
        int mCal = default(6);
        double sigmaFleet = default(0.086202);
        @class(FogNode);
        @display("i=device/server");
    gates:
        inout toRsu[3];
}
