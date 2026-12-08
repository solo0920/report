inputs:
    Left(5),
    Right(5);
variables:
    PH(0),
    PL(0);
PH = PivotHigh(High, Left, Right);
PL = PivotLow(Low, Left, Right);
Plot1(PH, "Pivot High");
Plot2(PL, "Pivot Low");
