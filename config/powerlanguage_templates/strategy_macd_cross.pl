inputs:
    Fast(12),
    Slow(26),
    Signal(9);
variables:
    MacdLine(0),
    SignalLine(0);
MacdLine = XAverage(Close, Fast) - XAverage(Close, Slow);
SignalLine = XAverage(MacdLine, Signal);
if CrossesAbove(MacdLine, SignalLine) then
    Buy next bar at market;
if CrossesBelow(MacdLine, SignalLine) then
    Sell next bar at market;
