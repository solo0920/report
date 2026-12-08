inputs:
    Fast(12),
    Slow(26),
    Signal(9);
variables:
    MacdLine(0),
    SignalLine(0);
MacdLine = XAverage(Close, Fast) - XAverage(Close, Slow);
SignalLine = XAverage(MacdLine, Signal);
Plot1(MacdLine, "MACD");
Plot2(SignalLine, "Signal");
Plot3(MacdLine - SignalLine, "Histogram");
