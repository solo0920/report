inputs:
    Length(20);
variables:
    Avg(0);
Avg = Average(Close, Length);
Plot1(Avg, "SMA");
