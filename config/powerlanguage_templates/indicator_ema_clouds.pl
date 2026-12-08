inputs:
    Short1(8),
    Long1(9),
    Short2(5),
    Long2(12),
    Short3(34),
    Long3(50),
    Short4(72),
    Long4(89),
    Short5(180),
    Long5(200);
variables:
    Src(0);
Src = (High + Low) / 2;
Plot1(XAverage(Src, Short1), "EMA8");
Plot2(XAverage(Src, Long1), "EMA9");
Plot3(XAverage(Src, Short2), "EMA5");
Plot4(XAverage(Src, Long2), "EMA12");
Plot5(XAverage(Src, Short3), "EMA34");
Plot6(XAverage(Src, Long3), "EMA50");
Plot7(XAverage(Src, Short4), "EMA72");
Plot8(XAverage(Src, Long4), "EMA89");
Plot9(XAverage(Src, Short5), "EMA180");
Plot10(XAverage(Src, Long5), "EMA200");
