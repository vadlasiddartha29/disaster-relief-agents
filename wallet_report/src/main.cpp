// main.cpp - demonstration of the wallet analyzer
// Compile: g++ -std=c++17 -O2 -Wall -Wextra main.cpp -o wallet_demo

#include "wallet.h"

void printInterval(string label, Interval v) {
    if (!v.found) { cout << label << ": none\n"; return; }
    cout << label << ": " << money(v.sum) << " over positions " << v.startPos
         << ".." << v.endPos << " (tx " << v.firstTxId << " @t=" << v.firstTs
         << " -> tx " << v.lastTxId << " @t=" << v.lastTs << ")\n";
}

void runDemo() {
    // Demo 1: ledger, transfer and history
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 10000);               // 100.00
    w.deposit(2, 5, 1002, 5000);                //  50.00
    w.withdraw(3, 10, 1001, 2500);              //  25.00
    w.transfer(4, 15, 1001, 1002, 3000);        //  30.00 from 1001 to 1002
    cout << "replay tx 3      -> " << statusName(w.withdraw(3, 16, 1001, 2500)) << "\n";
    cout << "withdraw 45.01   -> " << statusName(w.withdraw(5, 16, 1001, 4501)) << "\n";
    ll b = 0;
    w.balance(1001, b);
    cout << "balance 1001     = " << money(b) << "\n";
    w.balance(1002, b);
    cout << "balance 1002     = " << money(b) << "\n";
    cout << "history of 1001 (newest first):\n";
    vector<HistoryRow> rows = w.history(1001, 10);
    for (int i = 0; i < (int)rows.size(); i++) {
        cout << "  tx " << rows[i].txId << " t=" << rows[i].ts << " "
             << money(rows[i].signedAmount);
        if (rows[i].hasPeer) cout << " peer " << rows[i].peerId;
        cout << "\n";
    }

    // Demo 2: fraud window (count rule, then sum rule)
    WalletAnalyzer f;
    f.deposit(1, 0, 2001, 1000000);
    f.withdraw(2, 10, 2001, 100000);
    f.withdraw(3, 20, 2001, 100000);
    f.withdraw(4, 30, 2001, 100000);
    f.withdraw(5, 40, 2001, 100000);
    f.withdraw(6, 200, 2001, 100000);
    f.withdraw(7, 210, 2001, 450000);
    cout << "fraud alerts:\n";
    for (int i = 0; i < (int)f.alerts().size(); i++) {
        Alert a = f.alerts()[i];
        cout << "  tx " << a.txId << " acct " << a.account << " t=" << a.ts
             << " count=" << a.count << " sum=" << money(a.sum) << "\n";
    }

    // Demo 3: Kadane
    WalletAnalyzer k;
    k.deposit(1, 1, 3001, 1000);
    k.withdraw(2, 2, 3001, 200);
    k.deposit(3, 3, 3001, 300);
    k.withdraw(4, 4, 3001, 900);
    k.deposit(5, 5, 3001, 400);
    k.deposit(6, 6, 3001, 100);
    k.withdraw(7, 7, 3001, 50);
    printInterval("max net inflow ", k.maxNetInflow(3001));
    printInterval("max net outflow", k.maxNetOutflow(3001));

    // Demo 4: two pointers
    WalletAnalyzer p;
    p.deposit(1, 0, 4001, 100000);
    ll amounts[7] = {200, 300, 100, 100, 500, 200, 300};
    for (int i = 0; i < 7; i++) p.withdraw(10 + i, 1 + i, 4001, amounts[i]);
    TargetResult tr = p.outflowRunsWithSum(4001, 600);
    cout << "outflow runs summing to 6.00: " << tr.count << ", ";
    printInterval("longest", tr.longest);
}

int main() {
    runDemo();
    return 0;
}
