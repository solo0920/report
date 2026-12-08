inputs:
    Fast(20),
    Slow(60);
variables:
    FastAvg(0),
    SlowAvg(0);
FastAvg = Average(Close, Fast);
SlowAvg = Average(Close, Slow);
if CrossesAbove(FastAvg, SlowAvg) then
    Buy next bar at market;
if CrossesBelow(FastAvg, SlowAvg) then
    Sell next bar at market;
