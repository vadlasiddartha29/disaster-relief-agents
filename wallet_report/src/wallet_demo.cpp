#include <iostream>

#include "wallet_engine.hpp"
using namespace std;

static void showInterval(const char* label, const Interval& v) {
    if (!v.ok) {
        cout << label << ": none\n";
        return;
    }
    cout << label << ": " << fmtCents(v.sum) << " over positions " << v.l << ".." << v.r
         << " (tx " << v.firstTx << " @t=" << v.firstTs << " -> tx " << v.lastTx
         << " @t=" << v.lastTs << ")\n";
}

int main() {
    // Demo 1: ledger, transfer, history (window 60 s)
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 10000);         // 100.00
    w.deposit(2, 5, 1002, 5000);          //  50.00
    w.withdraw(3, 10, 1001, 2500);        //  25.00
    w.transfer(4, 15, 1001, 1002, 3000);  //  30.00 from 1001 to 1002
    cout << "replay tx 3      -> " << statusName(w.withdraw(3, 16, 1001, 2500)) << "\n";
    cout << "withdraw 45.01   -> " << statusName(w.withdraw(5, 16, 1001, 4501)) << "\n";
    i64 b = 0;
    w.balance(1001, b);
    cout << "balance 1001     = " << fmtCents(b) << "\n";
    w.balance(1002, b);
    cout << "balance 1002     = " << fmtCents(b) << "\n";
    cout << "history of 1001 (newest first):\n";
    for (const HistRow& r : w.history(1001, 10))
        cout << "  tx " << r.txId << " t=" << r.ts << " " << fmtCents(r.signedAmount)
             << (r.hasPeer ? " peer " + to_string(r.peer) : string()) << "\n";

    // Demo 2: fraud window - 3 outflows within 60 s, then a sum-rule alert
    WalletAnalyzer f;
    f.deposit(1, 0, 2001, 1000000);
    f.withdraw(2, 10, 2001, 100000);
    f.withdraw(3, 20, 2001, 100000);
    f.withdraw(4, 30, 2001, 100000);
    f.withdraw(5, 40, 2001, 100000);
    f.withdraw(6, 200, 2001, 100000);
    f.withdraw(7, 210, 2001, 450000);
    cout << "fraud alerts:\n";
    for (const Alert& a : f.alerts())
        cout << "  tx " << a.txId << " acct " << a.account << " t=" << a.ts
             << " count=" << a.count << " sum=" << fmtCents(a.sum) << "\n";

    // Demo 3: Kadane and two pointers on one account
    WalletAnalyzer k;
    k.deposit(1, 1, 3001, 1000);
    k.withdraw(2, 2, 3001, 200);
    k.deposit(3, 3, 3001, 300);
    k.withdraw(4, 4, 3001, 900);
    k.deposit(5, 5, 3001, 400);
    k.deposit(6, 6, 3001, 100);
    k.withdraw(7, 7, 3001, 50);
    showInterval("max net inflow ", k.maxNetInflow(3001));
    showInterval("max net outflow", k.maxNetOutflow(3001));
    WalletAnalyzer p;
    p.deposit(1, 0, 4001, 100000);
    i64 amts[] = {200, 300, 100, 100, 500, 200, 300};
    for (int i = 0; i < 7; ++i) p.withdraw(10 + i, 1 + i, 4001, amts[i]);
    TargetResult tr = p.outflowIntervalsWithSum(4001, 600);
    cout << "outflow runs summing to 6.00: " << tr.count << ", ";
    showInterval("longest", tr.longest);
    return 0;
}
