inputs:
    Length(14),
    Entry(30),
    Exit(50);
variables:
    R(0);
R = RSI(Close, Length);
if CrossesBelow(R, Entry) then
    Buy next bar at market;
if CrossesAbove(R, Exit) then
    Sell next bar at market;
