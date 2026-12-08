inputs:
    Length(20);
variables:
    Upper(0),
    Lower(0);
Upper = Highest(High, Length)[1];
Lower = Lowest(Low, Length)[1];
if CrossesAbove(Close, Upper) then
    Buy next bar at market;
if CrossesBelow(Close, Lower) then
    Sell next bar at market;
