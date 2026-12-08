inputs:
    Length(9),
    KSmooth(3),
    DSmooth(3);
variables:
    RSV(0),
    K(0),
    D(0);
RSV = (Close - Lowest(Low, Length)) / (Highest(High, Length) - Lowest(Low, Length)) * 100;
K = Average(RSV, KSmooth);
D = Average(K, DSmooth);
Plot1(K, "K");
Plot2(D, "D");
