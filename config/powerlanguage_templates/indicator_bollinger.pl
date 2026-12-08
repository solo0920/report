inputs:
    Length(20),
    NumDevs(2);
variables:
    Avg(0),
    StdDev(0);
Avg = Average(Close, Length);
StdDev = StandardDev(Close, Length, 1);
Plot1(Avg + NumDevs * StdDev, "Upper");
Plot2(Avg, "Basis");
Plot3(Avg - NumDevs * StdDev, "Lower");
