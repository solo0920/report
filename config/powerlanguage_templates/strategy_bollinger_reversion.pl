inputs:
    Length(20),
    NumDevs(2);
variables:
    Avg(0),
    Lower(0);
Avg = Average(Close, Length);
Lower = Avg - NumDevs * StandardDev(Close, Length, 1);
if CrossesBelow(Close, Lower) then
    Buy next bar at market;
if CrossesAbove(Close, Avg) then
    Sell next bar at market;
